# Infrastructure (`infra/`)

The AWS SAM template (`template.yaml`) and/or AWS Console setup instructions for:

- 4 on-demand DynamoDB tables (`Stock`, `Requests`, `Claims`, `Activity`)
- 1 Python 3.12 AWS Lambda function with a Function URL (payload format v2, CORS configured)
- Optional Amazon SNS topic (`SNS_TOPIC_ARN`)
- AWS Amplify hosting configuration for `frontend/`

will be added here by the infra owner (`@person-d`).
