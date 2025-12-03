"""
Reusable email template module for shipping alerts.
Uses Tailwind-inspired dark theme with carrier-specific brand colors.
Follows modern email standards with table-based layouts for maximum compatibility.
"""

import urllib.parse
import datetime as dt
from zoneinfo import ZoneInfo


def html_escape(s):
    """Escape HTML special characters."""
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _format_event_time(last_local: str, last_utc: str) -> str:
    """Format event time as MM-DD-YY with PST time."""
    try:
        # Parse the UTC time
        if last_utc and "UTC" in last_utc:
            # Extract the datetime part (e.g., "2024-01-16 22:30 UTC")
            utc_str = last_utc.replace(" UTC", "").strip()
            try:
                utc_dt = dt.datetime.strptime(utc_str, "%Y-%m-%d %H:%M")
                utc_dt = utc_dt.replace(tzinfo=ZoneInfo("UTC"))
                
                # Convert to PST
                pst_dt = utc_dt.astimezone(ZoneInfo("America/Los_Angeles"))
                
                # Format as MM-DD-YY HH:MM PST
                date_str = pst_dt.strftime("%m-%d-%y")
                time_str = pst_dt.strftime("%I:%M %p").lstrip("0")
                
                # Determine if PST or PDT
                tz_abbr = "PST" if pst_dt.dst() == dt.timedelta(0) else "PDT"
                
                return f'{html_escape(date_str)} {html_escape(time_str)} {html_escape(tz_abbr)}'
            except (ValueError, AttributeError):
                pass
        
        # Fallback: try to parse last_local
        if last_local:
            try:
                local_str = last_local.strip()
                local_dt = dt.datetime.strptime(local_str, "%Y-%m-%d %H:%M")
                date_str = local_dt.strftime("%m-%d-%y")
                time_str = local_dt.strftime("%I:%M %p").lstrip("0")
                return f'{html_escape(date_str)} {html_escape(time_str)} PST'
            except (ValueError, AttributeError):
                pass
        
        # Final fallback
        return f'{html_escape(last_local)} <small style="color: #94A3B8; font-size: 12px;">({html_escape(last_utc)})</small>'
    except Exception:
        # Fallback to original format
        return f'{html_escape(last_local)} <small style="color: #94A3B8; font-size: 12px;">({html_escape(last_utc)})</small>'


def _format_checked_time(checked_local: str) -> str:
    """Format checked time in simple format: 'Checked at 12:01 AM on Dec 1'"""
    try:
        # Parse the timestamp (format: "2025-12-02 19:38" or similar)
        # Try different formats
        formats = [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%m/%d/%Y %H:%M",
        ]
        
        parsed_time = None
        for fmt in formats:
            try:
                parsed_time = dt.datetime.strptime(checked_local, fmt)
                break
            except ValueError:
                continue
        
        if not parsed_time:
            # Fallback to original if parsing fails
            return f'Checked at: <span style="color: #CBD5E1;">{html_escape(checked_local)}</span>'
        
        # Format as "12:01 AM on Dec 1"
        # Use %-I for hour without leading zero (Unix), or handle it manually
        hour = parsed_time.hour
        minute = parsed_time.minute
        am_pm = parsed_time.strftime("%p")
        
        # Convert 24h to 12h format
        if hour == 0:
            hour_12 = 12
        elif hour > 12:
            hour_12 = hour - 12
        else:
            hour_12 = hour
        
        time_str = f"{hour_12}:{minute:02d} {am_pm}"
        month_abbr = parsed_time.strftime("%b")
        day = parsed_time.day
        
        return f'Checked at <span style="color: #CBD5E1;">{html_escape(time_str)}</span> on <span style="color: #CBD5E1;">{html_escape(month_abbr)} {day}</span>'
    except Exception:
        # Fallback to original format if anything fails
        return f'Checked at: <span style="color: #CBD5E1;">{html_escape(checked_local)}</span>'


# Carrier brand colors (official brand colors)
CARRIER_COLORS = {
    "usps": {
        "primary": "#004B87",  # USPS Blue
        "secondary": "#FFC72C",  # USPS Gold (for accents)
        "badge": "#004B87",
    },
    "ups": {
        "primary": "#5C1F00",  # UPS Brown
        "secondary": "#FFB500",  # UPS Gold
        "badge": "#5C1F00",
    },
    "fedex": {
        "primary": "#4D148C",  # FedEx Purple
        "secondary": "#FF6600",  # FedEx Orange
        "badge": "#4D148C",
    },
    "dhl_express": {
        "primary": "#FFCC00",  # DHL Yellow
        "secondary": "#D40511",  # DHL Red
        "badge": "#D40511",  # Use red for badge background, yellow text
    },
    "canada_post": {
        "primary": "#DA291C",  # Canada Post Red
        "secondary": "#FFC72C",
        "badge": "#DA291C",
    },
    "default": {
        "primary": "#6B7280",  # Gray-500
        "secondary": "#9CA3AF",  # Gray-400
        "badge": "#374151",  # Gray-700
    },
}

# Status color mappings
STATUS_CLASSES = {
    "PRE_TRANSIT": "warn",
    "TRANSIT": "info",
    "IN_TRANSIT": "info",
    "OUT_FOR_DELIVERY": "info",
    "DELIVERED": "ok",
    "EXCEPTION": "bad",
    "FAILURE": "bad",
    "UNDELIVERABLE": "bad",
}


def get_carrier_color(carrier_token: str, color_type: str = "badge") -> str:
    """Get carrier color by token. Returns badge color by default."""
    carrier_lower = (carrier_token or "").lower()
    carrier_colors = CARRIER_COLORS.get(carrier_lower, CARRIER_COLORS["default"])
    return carrier_colors.get(color_type, carrier_colors["badge"])


def get_status_class(status: str) -> str:
    """Get CSS class for tracking status."""
    status_upper = (status or "").upper().replace(" ", "_")
    if status_upper.startswith("RETURN"):
        return "muted"
    return STATUS_CLASSES.get(status_upper, "muted")


def render_carrier_badge(carrier_token: str, provider: str) -> str:
    """Render carrier badge with brand colors and rounded corners."""
    color = get_carrier_color(carrier_token, "badge")
    # Special handling for DHL (yellow text on red background)
    text_color = "#FFCC00" if carrier_token.lower() == "dhl_express" else "#FFFFFF"
    label = (provider or carrier_token or "Carrier").upper()
    return f'''
    <span style="display:inline-block;background-color:{color};color:{text_color};padding:8px 16px;border-radius:8px;font-size:12px;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;">
      {html_escape(label)}
    </span>
    '''


def get_email_styles() -> str:
    """Get complete CSS styles for email template (Tailwind dark theme inspired)."""
    return """
    <style type="text/css">
      /* Reset and base styles */
      body, table, td, p, a, li, blockquote {
        -webkit-text-size-adjust: 100%;
        -ms-text-size-adjust: 100%;
      }
      table, td {
        mso-table-lspace: 0pt;
        mso-table-rspace: 0pt;
      }
      img {
        -ms-interpolation-mode: bicubic;
        border: 0;
        outline: none;
        text-decoration: none;
      }
      
      /* Tailwind dark theme colors */
      :root {
        --bg-primary: #0F172A;      /* slate-900 */
        --bg-secondary: #1E293B;      /* slate-800 */
        --bg-tertiary: #334155;      /* slate-700 */
        --border: #334155;            /* slate-700 */
        --text-primary: #F1F5F9;      /* slate-100 */
        --text-secondary: #CBD5E1;   /* slate-300 */
        --text-muted: #94A3B8;       /* slate-400 */
        --link: #60A5FA;             /* blue-400 */
        --link-hover: #3B82F6;       /* blue-500 */
        --success: #10B981;           /* emerald-500 */
        --info: #3B82F6;              /* blue-500 */
        --warning: #F59E0B;          /* amber-500 */
        --error: #EF4444;             /* red-500 */
      }
      
      body {
        margin: 0 !important;
        padding: 0 !important;
        background-color: #FFFFFF !important;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
        color: var(--text-primary);
        line-height: 1.6;
        -webkit-font-smoothing: antialiased;
        -moz-osx-font-smoothing: grayscale;
      }
      
      /* Ensure no background shows through in email clients */
      table[role="presentation"] {
        border-collapse: collapse;
        border-spacing: 0;
      }
      
      .email-wrapper {
        background-color: var(--bg-primary);
        width: 100%;
        padding: 20px 0;
      }
      
      .email-container {
        max-width: 600px;
        margin: 0 auto;
        background-color: var(--bg-secondary);
        border-radius: 12px;
        overflow: hidden;
      }
      
      .email-header {
        background-color: var(--bg-tertiary);
        padding: 24px;
        border-bottom: 1px solid var(--border);
      }
      
      .email-title {
        font-size: 20px;
        font-weight: 700;
        color: var(--text-primary);
        margin: 0 0 8px 0;
        line-height: 1.3;
      }
      
      .email-subtitle {
        font-size: 14px;
        color: var(--text-muted);
        margin: 0;
        line-height: 1.5;
      }
      
      .email-link {
        color: var(--link);
        text-decoration: none;
        word-break: break-word;
      }
      
      .email-link:hover {
        color: var(--link-hover);
        text-decoration: underline;
      }
      
      .carrier-section {
        padding: 20px 24px;
        border-bottom: 1px solid var(--border);
      }
      
      .carrier-section:last-child {
        border-bottom: none;
      }
      
      .carrier-header {
        margin: 0 0 16px 0;
        display: flex;
        align-items: center;
        gap: 12px;
        flex-wrap: wrap;
      }
      
      .shipment-card {
        background-color: var(--bg-primary);
        border: 1px solid var(--border);
        border-radius: 8px;
        padding: 16px;
        margin-bottom: 12px;
      }
      
      .shipment-card:last-child {
        margin-bottom: 0;
      }
      
      .field-row {
        display: table;
        width: 100%;
        margin: 8px 0;
      }
      
      .field-label {
        display: table-cell;
        width: 100px;
        min-width: 100px;
        color: var(--text-muted);
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        vertical-align: top;
        padding-right: 12px;
        padding-top: 2px;
      }
      
      .field-value {
        display: table-cell;
        color: var(--text-primary);
        font-size: 14px;
        word-break: break-word;
        vertical-align: top;
      }
      
      .status-badge {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 9999px;
        font-size: 12px;
        font-weight: 500;
        border: 1px solid transparent;
      }
      
      .status-ok {
        background-color: rgba(16, 185, 129, 0.15);
        color: #6EE7B7;
        border-color: rgba(16, 185, 129, 0.3);
      }
      
      .status-info {
        background-color: rgba(59, 130, 246, 0.15);
        color: #93C5FD;
        border-color: rgba(59, 130, 246, 0.3);
      }
      
      .status-warn {
        background-color: rgba(245, 158, 11, 0.15);
        color: #FCD34D;
        border-color: rgba(245, 158, 11, 0.3);
      }
      
      .status-bad {
        background-color: rgba(239, 68, 68, 0.15);
        color: #FCA5A5;
        border-color: rgba(239, 68, 68, 0.3);
      }
      
      .status-muted {
        background-color: rgba(148, 163, 184, 0.15);
        color: #CBD5E1;
        border-color: rgba(148, 163, 184, 0.3);
      }
      
      .empty-state {
        padding: 24px;
        text-align: center;
        color: var(--text-muted);
      }
      
      .tracking-link {
        color: var(--link);
        text-decoration: none;
        font-weight: 500;
        word-break: break-all;
      }
      
      .tracking-link:hover {
        color: var(--link-hover);
        text-decoration: underline;
      }
      
      small {
        color: var(--text-muted);
        font-size: 12px;
      }
      
      /* Mobile responsive - force 100% width on mobile */
      @media only screen and (max-width: 600px) {
        /* Force full width on mobile */
        table[width="600"] {
          width: 100% !important;
          max-width: 100% !important;
        }
        
        /* Remove border radius on mobile for edge-to-edge */
        table[class="email-container"] {
          border-radius: 0 !important;
        }
        
        /* Adjust padding for mobile */
        td[style*="padding: 32px 28px"] {
          padding: 24px 20px !important;
        }
        
        td[style*="padding: 20px 24px"] {
          padding: 16px 20px !important;
        }
        
        /* Smaller title on mobile */
        h1[style*="font-size: 24px"] {
          font-size: 20px !important;
        }
        
        .field-label {
          width: 80px !important;
          min-width: 80px !important;
          font-size: 10px !important;
        }
        
        .field-value {
          font-size: 13px !important;
        }
        
        .shipment-card {
          padding: 12px !important;
        }
      }
      
      /* Dark mode support for email clients that support it */
      @media (prefers-color-scheme: dark) {
        .email-wrapper {
          background-color: var(--bg-primary);
        }
      }
    </style>
    """


def render_shipment_card(row: dict, track_link_template: str = None) -> str:
    """Render a single shipment card using table-based layout for email compatibility."""
    carrier_token = row.get("carrier_token", "")
    tracking_number = row.get("tracking_number", "")
    
    # Build tracking link
    if track_link_template and tracking_number:
        tracking_url = track_link_template.format(tn=urllib.parse.quote(tracking_number))
        tracking_html = f'<a href="{html_escape(tracking_url)}" class="tracking-link" style="color: #60A5FA; text-decoration: none; font-weight: 500; word-break: break-all;">{html_escape(tracking_number)}</a>'
    else:
        tracking_html = html_escape(tracking_number)
    
    # Build address
    addr_parts = [
        row.get("address1", ""),
        row.get("address2", ""),
        row.get("city", ""),
        row.get("state", ""),
        row.get("zip", ""),
        row.get("country", ""),
    ]
    address = ", ".join([x for x in addr_parts if x])
    
    # Build customer name
    full_name = (row.get("customer_name") or "").strip()
    company = (row.get("customer_company") or "").strip()
    if not full_name and company:
        name_line = html_escape(company)
    elif full_name and company and company.lower() != full_name.lower():
        name_line = f"{html_escape(full_name)} — {html_escape(company)}"
    else:
        name_line = html_escape(full_name) if full_name else "(no name)"
    
    # Status badge
    status = row.get("last_status", "")
    status_class = get_status_class(status)
    flag = row.get("flag", "")
    
    # Status badge styles
    status_styles = {
        "ok": "background-color: rgba(16, 185, 129, 0.15); color: #6EE7B7; border-color: rgba(16, 185, 129, 0.3);",
        "info": "background-color: rgba(59, 130, 246, 0.15); color: #93C5FD; border-color: rgba(59, 130, 246, 0.3);",
        "warn": "background-color: rgba(245, 158, 11, 0.15); color: #FCD34D; border-color: rgba(245, 158, 11, 0.3);",
        "bad": "background-color: rgba(239, 68, 68, 0.15); color: #FCA5A5; border-color: rgba(239, 68, 68, 0.3);",
        "muted": "background-color: rgba(148, 163, 184, 0.15); color: #CBD5E1; border-color: rgba(148, 163, 184, 0.3);",
    }
    badge_style = status_styles.get(status_class, status_styles["muted"])
    
    def render_field(label: str, value: str) -> str:
        return f'''
            <tr>
              <td style="width: 100px; min-width: 100px; color: #94A3B8; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; vertical-align: top; padding-right: 12px; padding-top: 2px; padding-bottom: 2px;">
                {html_escape(label)}
              </td>
              <td style="color: #F1F5F9; font-size: 14px; word-break: break-word; vertical-align: top; padding-bottom: 2px;">
                {value}
              </td>
            </tr>
        '''
    
    return f'''
            <tr>
              <td style="padding: 0 0 16px 0;">
                <!-- Card with rounded corners and border -->
                <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%" style="background-color: #334155; border-radius: 12px; -webkit-border-radius: 12px; -moz-border-radius: 12px; overflow: hidden;">
                  <tr>
                    <td style="padding: 1px; border-radius: 12px; -webkit-border-radius: 12px; -moz-border-radius: 12px;">
                      <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%" style="background-color: #0F172A; border-radius: 11px; -webkit-border-radius: 11px; -moz-border-radius: 11px;">
                        <tr>
                          <td style="padding: 20px;">
                            <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%">
                              {render_field("Flag", f'<span class="status-badge status-{status_class}" style="display: inline-block; padding: 4px 10px; border-radius: 9999px; font-size: 12px; font-weight: 500; border: 1px solid transparent; {badge_style}">{html_escape(flag)}</span>')}
                              {render_field("Tracking", tracking_html)}
                              {render_field("Order #", html_escape(row.get("order_number", "")))}
                              {render_field("Items", html_escape(row.get("items", "")))}
                              {render_field("Customer", name_line)}
                              {render_field("Address", html_escape(address))}
                              {render_field("Label Date", html_escape(row.get("order_date", "")))}
                              {render_field("Last Event", f'{html_escape(status)} — <small style="color: #94A3B8; font-size: 12px;">{html_escape(row.get("last_details", ""))}</small>')}
                              {render_field("Event Time", _format_event_time(row.get("last_local", ""), row.get("last_utc", "")))}
                            </table>
                          </td>
                        </tr>
                      </table>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
    '''


def render_email_html(
    groups: dict,
    checked_local: str,
    timezone: str,
    business_website: str = None,
    track_links: dict = None,
) -> str:
    """
    Render complete email HTML with modern dark theme.
    Uses table-based layout for maximum email client compatibility.
    
    Args:
        groups: Dict mapping carrier names to lists of shipment rows
        checked_local: Local timestamp string when check was performed
        timezone: Timezone name
        business_website: Optional business website URL
        track_links: Dict mapping carrier tokens to tracking URL templates
    
    Returns:
        Complete HTML email string
    """
    track_links = track_links or {}
    
    # Build header matching the example style: title, website link, checked time, separator line
    website_link_html = ""
    if business_website:
        # Clean the website URL
        clean_url = business_website.replace("https://", "").replace("http://", "").replace("www.", "")
        href = business_website if business_website.startswith(("http://", "https://")) else f"https://{business_website}"
        # Format as just "domain.com"
        website_link_html = f'''
          <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%">
            <tr>
              <td style="padding: 8px 0 0 0;">
                <a href="{html_escape(href)}" style="color: #60A5FA; text-decoration: none; font-size: 14px;">{html_escape(clean_url)}</a>
              </td>
            </tr>
          </table>
        '''
    
    # Header structure: Title, Link, Checked time
    # Rounded top corners only
    header = f'''
    <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" style="width: 600px; background: linear-gradient(135deg, #1E293B 0%, #334155 100%); border-radius: 12px 12px 0 0; -webkit-border-radius: 12px 12px 0 0; -moz-border-radius: 12px 12px 0 0;">
      <tr>
        <td style="padding: 28px 28px 20px 28px; border-radius: 12px 12px 0 0; -webkit-border-radius: 12px 12px 0 0; -moz-border-radius: 12px 12px 0 0;">
          <!-- Title -->
          <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%">
            <tr>
              <td style="padding: 0 0 12px 0;">
                <h1 style="font-size: 24px; font-weight: 700; color: #60A5FA; margin: 0; line-height: 1.2; letter-spacing: -0.02em;">
                  Tracking Stagnation &amp; Issue Alerts
                </h1>
              </td>
            </tr>
          </table>
          
          {website_link_html}
          
          <!-- Checked time - simplified format -->
          <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%">
            <tr>
              <td style="padding: 12px 0 0 0;">
                <p style="font-size: 13px; color: #94A3B8; margin: 0; line-height: 1.5;">
                  {_format_checked_time(checked_local)}
                </p>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
    '''
    
    # Build carrier sections
    sections = []
    for carrier_name, rows in groups.items():
        if not rows:
            continue
        
        carrier_token = rows[0].get("carrier_token", "")
        provider = rows[0].get("provider", carrier_name)
        track_link_template = track_links.get(carrier_token, "")
        
        badge_html = render_carrier_badge(carrier_token, provider)
        shipment_cards = "".join([
            render_shipment_card(row, track_link_template)
            for row in rows
        ])
        
        sections.append(f'''
    <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" style="width: 600px; background-color: #1E293B;">
      <tr>
        <td style="padding: 24px 28px; background-color: #1E293B;">
          <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%">
            <tr>
              <td style="padding: 0 0 20px 0;">
                {badge_html}
              </td>
            </tr>
            {shipment_cards}
          </table>
        </td>
      </tr>
    </table>
        ''')
    
    # Empty state
    if not sections:
        sections.append('''
    <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" style="width: 600px; background-color: #1E293B; border-radius: 0 0 12px 12px; -webkit-border-radius: 0 0 12px 12px; -moz-border-radius: 0 0 12px 12px;">
      <tr>
        <td style="padding: 24px; text-align: center; color: #94A3B8; background-color: #1E293B; border-radius: 0 0 12px 12px; -webkit-border-radius: 0 0 12px 12px; -moz-border-radius: 0 0 12px 12px;">
          <span class="status-badge status-muted" style="display: inline-block; padding: 4px 10px; border-radius: 9999px; font-size: 12px; font-weight: 500; background-color: rgba(148, 163, 184, 0.15); color: #CBD5E1; border: 1px solid rgba(148, 163, 184, 0.3);">No Alerts</span>
          <p style="margin: 12px 0 0 0; font-size: 14px;">Nothing requiring attention.</p>
        </td>
      </tr>
    </table>
        ''')
    
    # Add rounded bottom corners to the last section
    if sections:
        last_section = sections[-1]
        # Replace the last section's table style to add bottom border-radius
        if 'border-bottom: 1px solid #334155;' in last_section:
            last_section = last_section.replace(
                'style="width: 600px; background-color: #1E293B; border-bottom: 1px solid #334155;"',
                'style="width: 600px; background-color: #1E293B; border-radius: 0 0 12px 12px; -webkit-border-radius: 0 0 12px 12px; -moz-border-radius: 0 0 12px 12px;"'
            )
        else:
            # For empty state or sections without border-bottom
            last_section = last_section.replace(
                'style="width: 600px; background-color: #1E293B;"',
                'style="width: 600px; background-color: #1E293B; border-radius: 0 0 12px 12px; -webkit-border-radius: 0 0 12px 12px; -moz-border-radius: 0 0 12px 12px;"'
            )
        
        # Also add border-radius to the inner td of the last section
        if 'padding: 24px 28px' in last_section:
            last_section = last_section.replace(
                'style="padding: 24px 28px; background-color: #1E293B;">',
                'style="padding: 24px 28px; background-color: #1E293B; border-radius: 0 0 12px 12px; -webkit-border-radius: 0 0 12px 12px; -moz-border-radius: 0 0 12px 12px;">'
            )
        elif 'padding: 24px; text-align: center' in last_section:
            # Already has border-radius from empty state
            pass
        
        # Replace the last section in the list
        sections[-1] = last_section
    
    # Combine everything with table-based wrapper for email client compatibility
    # Fixed 600px width for desktop, responsive for mobile
    # No background on outer wrapper - email clients will use their default background
    html = f'''<!DOCTYPE html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <meta name="x-apple-disable-message-reformatting">
  <title>Shipping Alerts</title>
  {get_email_styles()}
  <!--[if mso]>
  <style type="text/css">
    body, table, td {{font-family: Arial, sans-serif !important;}}
  </style>
  <![endif]-->
</head>
<body style="margin: 0; padding: 0; background-color: #FFFFFF; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;">
  <!-- Outer wrapper - white background for wider screens -->
  <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="100%" style="width: 100%; background-color: #FFFFFF;">
    <tr>
      <td align="center" style="padding: 20px 0; background-color: #FFFFFF;">
        <!-- Main email container - fixed 600px width with explicit width attributes -->
        <!--[if mso]>
        <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" style="width: 600px;">
        <tr>
        <td width="600" style="width: 600px;">
        <![endif]-->
        <table role="presentation" cellspacing="0" cellpadding="0" border="0" width="600" style="width: 600px !important; max-width: 600px !important; min-width: 600px; background-color: #1E293B !important; border-radius: 12px; overflow: hidden; mso-table-lspace: 0pt; mso-table-rspace: 0pt;">
          {header}
          {''.join(sections)}
        </table>
        <!--[if mso]>
        </td>
        </tr>
        </table>
        <![endif]-->
      </td>
    </tr>
  </table>
</body>
</html>'''
    
    return html

