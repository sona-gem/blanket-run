
# AWS Infrastructure

Blanket Run uses AWS-managed services to support its volunteer coordination platform.

## Deployment Region

- AWS Region: `ap-southeast-2` (Asia Pacific — Sydney)
- Deployment method: AWS Management Console
- Backend runtime: Python 3.12

## Architecture

```text
Frontend (AWS Amplify)
        |
        | HTTPS
        v
AWS Lambda Function URL
        |
        v
BlanketRun-API
        |
        +---- Amazon DynamoDB
        |       +---- Stock
        |       +---- Requests
        |       +---- Claims
        |       +---- Activity
        |
        +---- Amazon SNS
                +---- BlanketRun-Alerts
```

## DynamoDB Tables

All four tables use on-demand capacity (PAY_PER_REQUEST).

| Table | Partition Key | Sort Key |
|---|---|---|
| Stock | pointId (String) | item (String) |
| Requests | shelterId (String) | item (String) |
| Claims | claimId (String) | None |
| Activity | feed (String) | sk (String) |

## AWS Lambda

- Function name: `BlanketRun-API`
- Runtime: Python 3.12
- Memory: 128 MB
- Timeout: 30 seconds
- Execution role: `BlanketRun-Lambda-Role`
- Invocation: Lambda Function URL
- Authentication: NONE

### Function URL

The Function URL provides the HTTPS endpoint used by the frontend.

CORS is configured through the Function URL settings.

Current configuration:
- Allowed origins: `*`
- Allowed methods: `*`
- Allowed headers: `content-type`
- Credentials: Disabled

Restrict allowed origins to the deployed frontend domain before production use.

## IAM Permissions

The Lambda execution role has:

- `AWSLambdaBasicExecutionRole` for CloudWatch logging.
- `BlanketRun-DynamoDB-Access` for access to the four application tables.
- `BlanketRun-SNS-Publish` for publishing notifications.

Permissions are scoped to the required resources.

## Amazon SNS

- Topic: `BlanketRun-Alerts`
- Type: Standard
- Subscription: Email
- Environment variable: `SNS_TOPIC_ARN`

The SNS publishing integration was verified independently. Application-level notification integration must also be tested.

## AWS Amplify

The frontend is intended to be hosted through AWS Amplify.

The frontend deployment and API environment variable configuration are pending.

Expected environment variable:

`VITE_API_URL`

## Operational Notes

- The Lambda Function URL is publicly accessible.
- The prototype currently has no authentication.
- DynamoDB tables use on-demand billing.
- AWS Budget monitoring is configured separately.
- Lambda account-level concurrent execution quota: 10.

Do not commit AWS credentials, secret keys, or local environment files.
