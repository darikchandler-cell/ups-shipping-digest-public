# Lambda Functions Audit Report
**Date:** December 2, 2025  
**Functions Checked:** All functions with "shipping-alerts" in name

## Summary

Found **4 Lambda functions** with "shipping-alerts" in the name:
1. `bis-shipping-alerts` ✅ (Latest - Dec 2, 2025)
2. `bls-shipping-alerts` ⚠️ (Older version - Nov 3, 2025)
3. `fxl-shipping-alerts` ⚠️ (Older version - Nov 3, 2025)
4. `lvl-shipping-alerts` ❌ (Older version - Nov 3, 2025, **HAS ERRORS**)

---

## Function Details

### 1. bis-shipping-alerts ✅
- **Status:** Up to date
- **Last Modified:** 2025-12-02T04:00:37.000+0000
- **Runtime:** python3.13
- **Handler:** lambda_function.lambda_handler
- **Timeout:** 300 seconds
- **Memory:** 512 MB
- **Code Size:** 11,362 bytes (862 lines)
- **Code Match:** ✅ Matches local code exactly (MD5: 9f2cc4d1b9dfece8c0750caab3d99d3a)
- **Recent Errors:** 0 in last 24 hours

**Environment Variables:**
- WOO_CONSUMER_SECRET, WOO_ENABLE, WOO_PER_PAGE, WOO_AUTH_MODE, WOO_ORDER_STATUSES, WOO_LOOKBACK_DAYS, WOO_CONSUMER_KEY, WOO_BASE_URL (WooCommerce integration)
- FILTER_SHIPTO_NAME_PATTERNS, FILTER_MATCH_MODE, RETURN_ADDRESS_PATTERNS, DEBUG_RETURN_MATCH (Filtering)
- SES_FROM, SES_TO, SHIPPO_API_TOKEN, BUSINESS_NAME, BUSINESS_WEBSITE
- URL_SECRET, LOOKBACK_DAYS, MAX_TXNS, SUPPRESS_EMAIL_IF_EMPTY, KEEP_IN_TRANSIT_RETURNS

---

### 2. bls-shipping-alerts ⚠️
- **Status:** Needs update
- **Last Modified:** 2025-11-03T02:59:55.000+0000
- **Runtime:** python3.13
- **Handler:** lambda_function.lambda_handler
- **Timeout:** 300 seconds
- **Memory:** 512 MB
- **Code Size:** 11,325 bytes (860 lines)
- **Code Match:** ❌ Older version - missing email formatting improvement
- **Recent Errors:** 0 in last 24 hours

**Environment Variables:**
- SES_FROM, SES_TO, SHIPPO_API_TOKEN, BUSINESS_NAME, BUSINESS_WEBSITE
- URL_SECRET, LOOKBACK_DAYS, MAX_TXNS, SUPPRESS_EMAIL_IF_EMPTY

**Issues:**
- Missing the email sender display name formatting (see Code Differences below)

---

### 3. fxl-shipping-alerts ⚠️
- **Status:** Needs update
- **Last Modified:** 2025-11-03T02:59:57.000+0000
- **Runtime:** python3.13
- **Handler:** lambda_function.lambda_handler
- **Timeout:** 300 seconds
- **Memory:** 512 MB
- **Code Size:** 11,325 bytes (860 lines)
- **Code Match:** ❌ Older version - missing email formatting improvement
- **Recent Errors:** 0 in last 24 hours

**Environment Variables:**
- SES_FROM, SES_TO, SHIPPO_API_TOKEN, BUSINESS_NAME, BUSINESS_WEBSITE
- URL_SECRET, LOOKBACK_DAYS, MAX_TXNS, SUPPRESS_EMAIL_IF_EMPTY

**Issues:**
- Missing the email sender display name formatting (see Code Differences below)

---

### 4. lvl-shipping-alerts ❌
- **Status:** **HAS ERRORS** - Needs immediate attention
- **Last Modified:** 2025-11-03T02:59:58.000+0000
- **Runtime:** python3.13
- **Handler:** lambda_function.lambda_handler
- **Timeout:** 300 seconds
- **Memory:** 512 MB
- **Code Size:** 11,325 bytes (860 lines)
- **Code Match:** ❌ Older version - missing email formatting improvement
- **Recent Errors:** **1 error in last 24 hours**

**Environment Variables:**
- SES_FROM: `alerts@hollowventures.com`
- SES_TO, SHIPPO_API_TOKEN, BUSINESS_NAME, BUSINESS_WEBSITE
- URL_SECRET, LOOKBACK_DAYS, MAX_TXNS, SUPPRESS_EMAIL_IF_EMPTY

**CRITICAL ERROR:**
```
[ERROR] ClientError: An error occurred (AccessDenied) when calling the SendEmail operation: 
User `arn:aws:sts::231211042332:assumed-role/lvl-shipping-alerts-role-ijawu9hp/lvl-shipping-alerts' 
is not authorized to perform `ses:SendEmail' on resource 
`arn:aws:ses:us-west-2:231211042332:identity/alerts@hollowventures.com'
```

**Root Cause:**
The IAM role `lvl-shipping-alerts-role-ijawu9hp` does not have proper SES permissions. The role `shippo-tracking-digest-role-5asso57s` has an SES policy, but it appears `lvl-shipping-alerts` is using a different role that lacks SES permissions.

**Issues:**
1. ❌ **SES Permission Error** - IAM role missing SES SendEmail permission
2. ⚠️ Missing the email sender display name formatting (see Code Differences below)

---

## Code Differences

### Email Sender Formatting (Lines 668-675)

**Current Local Code (bis-shipping-alerts):**
```python
def send_email_html(from_addr, to_addrs, subject, html):
    # Format sender with display name
    source = f"Shipping Alerts <{from_addr}>"
    ses.send_email(
        Source=source,
        Destination={"ToAddresses": to_addrs},
        Message={"Subject": {"Data": subject}, "Body": {"Html": {"Data": html}}},
    )
```

**Older Deployed Code (bls, fxl, lvl):**
```python
def send_email_html(from_addr, to_addrs, subject, html):
    ses.send_email(
        Source=from_addr,  # Missing display name formatting
        Destination={"ToAddresses": to_addrs},
        Message={"Subject": {"Data": subject}, "Body": {"Html": {"Data": html}}},
    )
```

**Impact:** The newer version formats the sender as "Shipping Alerts <email@domain.com>" which provides better email client display, while the older versions just use the raw email address.

---

## IAM Policy Analysis

**Role:** `shippo-tracking-digest-role-5asso57s`  
**Policy:** `EmailSend`

The policy allows SES SendEmail with condition:
```json
{
  "Condition": {
    "StringLike": {
      "ses:FromAddress": [
        "alerts@hollowventures.com",
        "alerts@backyardlandscapesupply.com",
        "orders@hollowventures.com",
        "*@hollowventures.com"
      ]
    }
  }
}
```

**Note:** When using formatted sender like `"Shipping Alerts <alerts@hollowventures.com>"`, the IAM condition checks the `ses:FromAddress` which should extract just the email part. However, verify this works correctly with the formatted string.

---

## Recommendations

### Immediate Actions Required:

1. **Fix lvl-shipping-alerts IAM Permissions** ❌
   - Check the IAM role attached to `lvl-shipping-alerts`
   - Ensure it has SES SendEmail permission for `alerts@hollowventures.com`
   - Either attach the `EmailSend` policy or update the role's permissions

2. **Update Older Functions** ⚠️
   - Deploy latest code to:
     - `bls-shipping-alerts`
     - `fxl-shipping-alerts`
     - `lvl-shipping-alerts`
   - This will include the email sender formatting improvement

### Code Quality Issues Found:

1. **Email Formatting** - Older functions missing display name formatting
2. **No Critical Code Issues** - All functions use the same core logic, just version differences

### Deployment Commands:

```bash
# Update bls-shipping-alerts
cd bis-shipping-alerts-code
zip -r ../bls-shipping-alerts-update.zip .
aws lambda update-function-code --function-name bls-shipping-alerts --zip-file fileb://../bls-shipping-alerts-update.zip

# Update fxl-shipping-alerts
aws lambda update-function-code --function-name fxl-shipping-alerts --zip-file fileb://../bls-shipping-alerts-update.zip

# Update lvl-shipping-alerts (after fixing IAM)
aws lambda update-function-code --function-name lvl-shipping-alerts --zip-file fileb://../bls-shipping-alerts-update.zip
```

---

## Files Downloaded

All deployed code has been downloaded to:
- `deployed-lambdas/bis-shipping-alerts/lambda_function.py`
- `deployed-lambdas/bls-shipping-alerts/lambda_function.py`
- `deployed-lambdas/fxl-shipping-alerts/lambda_function.py`
- `deployed-lambdas/lvl-shipping-alerts/lambda_function.py`

You can compare these with your local code in `bis-shipping-alerts-code/lambda_function.py`.

