#!/bin/bash
# Check all shipping-alerts Lambda functions

FUNCTIONS="bls-shipping-alerts fxl-shipping-alerts lvl-shipping-alerts bis-shipping-alerts"

echo "=========================================="
echo "Checking Lambda Functions"
echo "=========================================="
echo ""

for func in $FUNCTIONS; do
  echo "=== $func ==="
  
  # Get configuration
  echo "📋 Configuration:"
  aws lambda get-function-configuration --function-name "$func" \
    --query '{FunctionName:FunctionName,Runtime:Runtime,Handler:Handler,Timeout:Timeout,MemorySize:MemorySize,LastModified:LastModified,CodeSize:CodeSize}' \
    --output json 2>&1
  
  # Get environment variable keys
  echo ""
  echo "🔐 Environment Variables (keys only):"
  aws lambda get-function-configuration --function-name "$func" \
    --query 'Environment.Variables | keys(@)' \
    --output table 2>/dev/null || echo "  None configured"
  
  # Download code
  echo ""
  echo "📥 Downloading code..."
  CODE_URL=$(aws lambda get-function --function-name "$func" --query 'Code.Location' --output text 2>/dev/null)
  
  if [ ! -z "$CODE_URL" ] && [ "$CODE_URL" != "None" ]; then
    curl -s "$CODE_URL" -o "${func}.zip"
    echo "✓ Downloaded to ${func}.zip"
    
    # Extract
    mkdir -p "$func"
    unzip -q -o "${func}.zip" -d "$func/" 2>/dev/null
    echo "✓ Extracted to $func/"
    
    # Show file structure
    echo ""
    echo "📁 Code files:"
    find "$func" -type f \( -name "*.py" -o -name "*.json" -o -name "requirements.txt" \) | head -10
  else
    echo "✗ Failed to download code"
  fi
  
  # Check recent errors
  echo ""
  echo "🔍 Recent errors (last 24h):"
  LOG_GROUP="/aws/lambda/$func"
  ERROR_COUNT=$(aws logs filter-log-events \
    --log-group-name "$LOG_GROUP" \
    --filter-pattern "ERROR" \
    --start-time $(date -u -d '24 hours ago' +%s)000 \
    --query 'events | length(@)' \
    --output text 2>/dev/null || echo "0")
  echo "  Error count: $ERROR_COUNT"
  
  if [ "$ERROR_COUNT" != "0" ] && [ "$ERROR_COUNT" != "None" ] && [ ! -z "$ERROR_COUNT" ]; then
    echo "  Recent error messages:"
    aws logs filter-log-events \
      --log-group-name "$LOG_GROUP" \
      --filter-pattern "ERROR" \
      --start-time $(date -u -d '24 hours ago' +%s)000 \
      --query 'events[-3:].message' \
      --output text 2>/dev/null | head -3
  fi
  
  echo ""
  echo ""
done

echo "=========================================="
echo "Summary"
echo "=========================================="
echo "All downloaded code is in: deployed-lambdas/"
echo ""

