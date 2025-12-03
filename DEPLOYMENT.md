# Lambda Deployment Guide

This repository contains the code for multiple shipping alerts Lambda functions that are automatically deployed via GitHub Actions.

## Lambda Functions

The following Lambda functions are managed in this repo:
- `bis-shipping-alerts`
- `bls-shipping-alerts`
- `fxl-shipping-alerts`
- `lvl-shipping-alerts`

## Automated Deployment

### GitHub Actions Setup

1. **Create IAM Role for GitHub Actions** (if not already done):
   ```bash
   # Create a role that GitHub Actions can assume
   # This role needs permissions to update Lambda functions
   ```

2. **Add GitHub Secret**:
   - Go to your GitHub repository settings
   - Navigate to Secrets and variables → Actions
   - Add a new secret: `AWS_ROLE_ARN`
   - Value: The ARN of the IAM role that has Lambda update permissions
   - Example: `arn:aws:iam::ACCOUNT_ID:role/github-actions-lambda-role`

3. **IAM Role Permissions Required**:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "lambda:UpdateFunctionCode",
           "lambda:GetFunction",
           "lambda:GetFunctionConfiguration"
         ],
         "Resource": [
           "arn:aws:lambda:us-west-2:ACCOUNT_ID:function:bis-shipping-alerts",
           "arn:aws:lambda:us-west-2:ACCOUNT_ID:function:bls-shipping-alerts",
           "arn:aws:lambda:us-west-2:ACCOUNT_ID:function:fxl-shipping-alerts",
           "arn:aws:lambda:us-west-2:ACCOUNT_ID:function:lvl-shipping-alerts"
         ]
       }
     ]
   }
   ```

4. **Trust Policy for GitHub Actions**:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
         },
         "Action": "sts:AssumeRoleWithWebIdentity",
         "Condition": {
           "StringEquals": {
             "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
           },
           "StringLike": {
             "token.actions.githubusercontent.com:sub": "repo:USERNAME/REPO_NAME:*"
           }
         }
       }
     ]
   }
   ```

### Deployment Triggers

The workflow automatically deploys when:
- Code is pushed to the `main` branch
- Changes are made to files in `bis-shipping-alerts-code/`
- The workflow file itself is updated
- Manual trigger via GitHub Actions UI (workflow_dispatch)

## Manual Deployment

If you need to deploy manually:

```bash
# Create deployment package
cd bis-shipping-alerts-code
zip -r ../lambda-deployment.zip .
cd ..

# Deploy to all functions
aws lambda update-function-code --function-name bis-shipping-alerts --zip-file fileb://lambda-deployment.zip
aws lambda update-function-code --function-name bls-shipping-alerts --zip-file fileb://lambda-deployment.zip
aws lambda update-function-code --function-name fxl-shipping-alerts --zip-file fileb://lambda-deployment.zip
aws lambda update-function-code --function-name lvl-shipping-alerts --zip-file fileb://lambda-deployment.zip
```

## Checking Lambda Functions

Use the provided script to check all Lambda functions:

```bash
./check-lambdas.sh
```

This will:
- List all shipping-alerts functions
- Download their code
- Check configurations
- Report any errors

## Code Structure

```
bis-shipping-alerts-code/
  └── lambda_function.py    # Main Lambda handler

.github/workflows/
  └── deploy-lambda.yml    # GitHub Actions deployment workflow
```

## Environment Variables

Each Lambda function has its own environment variables configured in AWS. These are not stored in git for security reasons. Update them via AWS Console or CLI:

```bash
aws lambda update-function-configuration \
  --function-name FUNCTION_NAME \
  --environment "Variables={KEY1=value1,KEY2=value2}"
```

## Troubleshooting

### Deployment Fails
- Check GitHub Actions logs
- Verify AWS_ROLE_ARN secret is set correctly
- Ensure IAM role has correct permissions
- Check AWS region matches (us-west-2)

### Lambda Function Errors
- Check CloudWatch logs: `/aws/lambda/FUNCTION_NAME`
- Verify environment variables are set
- Check IAM role permissions (especially SES for email sending)

### IAM Permission Issues
- Verify the Lambda execution role has SES permissions
- Check the EmailSend policy is attached to the role
- Ensure the role allows sending from the configured email addresses

