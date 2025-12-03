# Email Template Module

A reusable, modern email template for shipping alerts with Tailwind-inspired dark theme and carrier-specific brand colors.

## Features

- **Tailwind Dark Theme**: Modern dark color scheme inspired by Tailwind CSS
- **Carrier Brand Colors**: Official brand colors for UPS, FedEx, DHL, USPS, and Canada Post
- **Responsive Design**: Mobile and desktop optimized layouts
- **Email Standards**: Follows modern email best practices for maximum client compatibility
- **Reusable**: Single module that can be used across multiple Lambda functions

## Carrier Colors

The template uses official brand colors for each carrier:

- **UPS**: Brown (#5C1F00) with Gold accents
- **FedEx**: Purple (#4D148C) with Orange accents
- **DHL**: Red (#D40511) badge with Yellow (#FFCC00) text
- **USPS**: Blue (#004B87) with Gold accents
- **Canada Post**: Red (#DA291C)

## Usage

### Basic Usage

```python
from email_template import render_email_html

# Groups should be a dict mapping carrier names to lists of shipment rows
groups = {
    "UPS": [
        {
            "carrier_token": "ups",
            "provider": "UPS",
            "tracking_number": "1Z999AA10123456784",
            "order_number": "ORD-12345",
            "items": "Product A x2",
            "customer_name": "John Doe",
            "customer_company": "Acme Corp",
            "address1": "123 Main St",
            "city": "New York",
            "state": "NY",
            "zip": "10001",
            "country": "US",
            "order_date": "2024-01-15 10:30",
            "last_status": "IN_TRANSIT",
            "last_details": "Package in transit",
            "last_local": "2024-01-16 14:30",
            "last_utc": "2024-01-16 19:30 UTC",
            "flag": "No movement ≥24h (PRE_TRANSIT)",
        }
    ]
}

html = render_email_html(
    groups=groups,
    checked_local="2024-01-16 15:00",
    timezone="America/New_York",
    business_website="https://example.com",
    track_links={
        "ups": "https://www.ups.com/track?tracknum={tn}",
        "fedex": "https://www.fedex.com/fedextrack/?trknbr={tn}",
        "usps": "https://tools.usps.com/go/TrackConfirmAction?tLabels={tn}",
        "dhl_express": "https://www.dhl.com/global-en/home/tracking.html?tracking-id={tn}",
        "canada_post": "https://www.canadapost-postescanada.ca/track-reperage/en#/resultList?searchFor={tn}",
    }
)
```

### Integration with Lambda Functions

1. **Copy `email_template.py` to your Lambda function directory:**

```bash
cp email_template.py your-lambda-function/email_template.py
```

2. **Update your Lambda function to import and use the template:**

```python
from email_template import render_email_html

# In your lambda handler:
html = render_email_grouped(groups, checked_local, business_website)
```

3. **Package for deployment:**

When creating your deployment package, ensure `email_template.py` is included:

```bash
cd your-lambda-function
zip -r function.zip lambda_function.py email_template.py
```

## Email Structure

The template generates HTML emails with:

- **Header Section**: Title, subtitle, and optional business website link
- **Carrier Sections**: Grouped by carrier with brand-colored badges
- **Shipment Cards**: Individual cards for each shipment with all relevant details
- **Responsive Layout**: Adapts to mobile and desktop screen sizes

## Status Badges

Status badges use color-coded indicators:

- **OK** (Green): Delivered shipments
- **Info** (Blue): In transit, out for delivery
- **Warning** (Amber): Pre-transit, potential delays
- **Bad** (Red): Exceptions, failures, undeliverable
- **Muted** (Gray): Returned shipments, unknown status

## Customization

### Adding New Carriers

To add support for new carriers, update the `CARRIER_COLORS` dictionary in `email_template.py`:

```python
CARRIER_COLORS = {
    "your_carrier": {
        "primary": "#HEX_COLOR",
        "secondary": "#HEX_COLOR",
        "badge": "#HEX_COLOR",
    },
    # ... existing carriers
}
```

### Modifying Colors

The template uses CSS variables for easy customization. Modify the `get_email_styles()` function to change the color scheme.

## Email Client Compatibility

The template is designed to work with:

- ✅ Gmail (Web, iOS, Android)
- ✅ Outlook (Desktop, Web, Mobile)
- ✅ Apple Mail (macOS, iOS)
- ✅ Yahoo Mail
- ✅ Most modern email clients

The template uses:
- Table-based layouts for maximum compatibility
- Inline CSS for critical styles
- Media queries for responsive design
- Web-safe fonts with fallbacks

## Testing

To test the email template locally:

```python
from email_template import render_email_html

# Create test data
test_groups = {
    "UPS": [{
        "carrier_token": "ups",
        "provider": "UPS",
        "tracking_number": "1Z999AA10123456784",
        # ... other fields
    }]
}

html = render_email_html(
    groups=test_groups,
    checked_local="2024-01-16 15:00",
    timezone="America/New_York",
)

# Save to file for preview
with open("test_email.html", "w") as f:
    f.write(html)
```

Open `test_email.html` in a browser to preview the email.

## Deployment Notes

- Ensure `email_template.py` is included in your Lambda deployment package
- The module has no external dependencies beyond Python standard library
- Works with Python 3.7+ (uses type hints compatible with older Python versions)

