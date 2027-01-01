"""One-time AWS setup for Apple Watch alerts. Shows the plan; pass --apply to carry it out.

    python scripts/setup_watch_alerts.py --key ~/AuthKey_ABC123.p8 --key-id ABC123 --team-id XYZ789

Creates the DynamoDB table and the two SNS platform applications (Apple's production and sandbox
push services), lets the API and broadcaster Lambdas use them, and adds the environment variables
that turn alerts on. Safe to run again. Needs `pip install -e "python[aws]"` and AWS credentials.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

TABLE = "fiveonfive-alerts"
API_FUNCTION = "fiveonfive-api"
WS_FUNCTION = "fiveonfive-ws"
POLICY = "fiveonfive-watch-alerts"


def merged_environment(config: dict[str, Any], extra: dict[str, str]) -> dict[str, str]:
    """Lambda replaces the whole environment on update, so existing variables have to be sent back."""
    return {**(config.get("Environment") or {}).get("Variables", {}), **extra}


def policy(table_arn: str, sns_arns: list[str], *, publishes: bool) -> dict[str, Any]:
    """The API registers watches; the broadcaster reads them and publishes."""
    table_actions = ["dynamodb:PutItem", "dynamodb:DeleteItem"]
    sns_actions = ["sns:CreatePlatformEndpoint", "sns:SetEndpointAttributes"]
    if publishes:
        table_actions += ["dynamodb:Scan", "dynamodb:GetItem"]
        sns_actions = ["sns:Publish"]
    endpoints = [arn.replace(":app/", ":endpoint/") + "/*" for arn in sns_arns]
    return {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": table_actions, "Resource": table_arn},
            {"Effect": "Allow", "Action": sns_actions, "Resource": sns_arns + endpoints},
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", type=Path, required=True, help="Apple push key (.p8)")
    parser.add_argument("--key-id", required=True, help="ID of that key")
    parser.add_argument("--team-id", required=True, help="Apple Developer team ID")
    parser.add_argument("--bundle-id", default="com.caleflat.fiveonfive.watchkitapp", help="Watch app bundle ID")
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--apply", action="store_true", help="Make the changes")
    args = parser.parse_args()
    key = args.key.expanduser().read_text()
    if "BEGIN PRIVATE KEY" not in key:
        parser.error(f"{args.key} is not an Apple .p8 key")

    import boto3

    session = boto3.Session(region_name=args.region)
    account = session.client("sts").get_caller_identity()["Account"]
    print(f"AWS account {account}, {args.region}")
    print(f"  DynamoDB table   {TABLE}")
    print(f"  SNS applications fiveonfive-watch (APNS, APNS_SANDBOX) for {args.bundle_id}")
    print(f"  Lambda settings  {API_FUNCTION}, {WS_FUNCTION}: role policy {POLICY} and environment variables")
    if not args.apply:
        print("Nothing changed. Run again with --apply to do this.")
        return

    dynamodb = session.client("dynamodb")
    try:
        dynamodb.create_table(
            TableName=TABLE,
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
        )
    except dynamodb.exceptions.ResourceInUseException:
        pass
    dynamodb.get_waiter("table_exists").wait(TableName=TABLE)
    table_arn = dynamodb.describe_table(TableName=TABLE)["Table"]["TableArn"]
    ttl = dynamodb.describe_time_to_live(TableName=TABLE)["TimeToLiveDescription"]["TimeToLiveStatus"]
    if ttl == "DISABLED":
        dynamodb.update_time_to_live(
            TableName=TABLE, TimeToLiveSpecification={"Enabled": True, "AttributeName": "ttl"}
        )

    sns = session.client("sns")
    credentials = {
        "PlatformCredential": key,
        "PlatformPrincipal": args.key_id,
        "ApplePlatformTeamID": args.team_id,
        "ApplePlatformBundleID": args.bundle_id,
    }
    arns = {}
    for platform in ("APNS", "APNS_SANDBOX"):
        arn = f"arn:aws:sns:{args.region}:{account}:app/{platform}/fiveonfive-watch"
        try:
            sns.set_platform_application_attributes(PlatformApplicationArn=arn, Attributes=credentials)
        except sns.exceptions.NotFoundException:
            arn = sns.create_platform_application(
                Name="fiveonfive-watch", Platform=platform, Attributes=credentials
            )["PlatformApplicationArn"]
        arns[platform] = arn

    functions, iam = session.client("lambda"), session.client("iam")
    variables = {
        "NBA_ALERTS_TABLE": TABLE,
        "ALERTS_SNS_APNS_ARN": arns["APNS"],
        "ALERTS_SNS_APNS_SANDBOX_ARN": arns["APNS_SANDBOX"],
    }
    # One role may serve both functions, so each function gets a policy of its own name
    for function, publishes in ((API_FUNCTION, False), (WS_FUNCTION, True)):
        config = functions.get_function_configuration(FunctionName=function)
        iam.put_role_policy(
            RoleName=config["Role"].rsplit("/", 1)[-1],
            PolicyName=f"{POLICY}-{'send' if publishes else 'register'}",
            PolicyDocument=json.dumps(policy(table_arn, list(arns.values()), publishes=publishes)),
        )
        functions.update_function_configuration(
            FunctionName=function,
            Environment={"Variables": merged_environment(config, variables)},
            RevisionId=config["RevisionId"],
        )
        functions.get_waiter("function_updated_v2").wait(FunctionName=function)
        print(f"Updated {function}")
    print("Done. Alerts are on once the code from this branch is deployed.")


if __name__ == "__main__":
    main()
