#!/bin/bash
# Test all shipping-alerts Lambda functions

FUNCTIONS=("bis-shipping-alerts" "bls-shipping-alerts" "fxl-shipping-alerts" "lvl-shipping-alerts")

for func in "${FUNCTIONS[@]}"; do
  echo "=========================================="
  echo "Testing: $func"
  echo "=========================================="
  
  # Get URL_SECRET if configured
  URL_SECRET=$(aws lambda get-function-configuration \
    --function-name "$func" \
    --query 'Environment.Variables.URL_SECRET' \
    --output text 2>/dev/null)
  
  # Prepare payload
  if [ "$URL_SECRET" != "None" ] && [ ! -z "$URL_SECRET" ] && [ "$URL_SECRET" != "null" ]; then
    PAYLOAD="{\"secret\":\"$URL_SECRET\"}"
    echo "Using URL_SECRET authentication"
  else
    PAYLOAD="{}"
    echo "No URL_SECRET configured"
  fi
  
  # Invoke function
  echo "Invoking function..."
  INVOKE_RESULT=$(aws lambda invoke \
    --function-name "$func" \
    --payload "$PAYLOAD" \
    --cli-binary-format raw-in-base64-out \
    "/tmp/${func}-response.json" 2>&1)
  
  echo "$INVOKE_RESULT"
  
  # Show response
  echo ""
  echo "Response:"
  if command -v jq &> /dev/null; then
    cat "/tmp/${func}-response.json" | jq '.' 2>/dev/null || cat "/tmp/${func}-response.json"
  else
    cat "/tmp/${func}-response.json"
  fi
  
  # Check for errors in response
  if grep -qi "error" "/tmp/${func}-response.json" 2>/dev/null; then
    echo ""
    echo "⚠️  ERROR DETECTED in response!"
  fi
  
  echo ""
  echo ""
done

# Check CloudWatch logs for errors
echo "=========================================="
echo "Checking CloudWatch Logs for Recent Errors"
echo "=========================================="
for func in "${FUNCTIONS[@]}"; do
  echo ""
  echo "=== $func ==="
  ERROR_COUNT=$(aws logs filter-log-events \
    --log-group-name "/aws/lambda/$func" \
    --filter-pattern "ERROR" \
    --start-time $(($(date +%s) - 3600))000 \
    --query 'events | length(@)' \
    --output text 2>/dev/null || echo "0")
  
  if [ "$ERROR_COUNT" != "0" ] && [ "$ERROR_COUNT" != "None" ] && [ ! -z "$ERROR_COUNT" ]; then
    echo "⚠️  Found $ERROR_COUNT error(s) in last hour"
    echo "Recent error:"
    aws logs filter-log-events \
      --log-group-name "/aws/lambda/$func" \
      --filter-pattern "ERROR" \
      --start-time $(($(date +%s) - 3600))000 \
      --query 'events[-1].message' \
      --output text 2>/dev/null | head -1
  else
    echo "✅ No errors in last hour"
  fi
done

