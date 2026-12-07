# The Division 2 Status Watch

A small web app and background monitor for The Division 2. It checks Ubisoft's status display every 3, 5, 10, 15, 20, 25, 30, or 60 minutes and can send a notification when the reported status changes to any status you select.

The monitor reads Ubisoft's live `gameStatuses` JSON endpoint for PC, PlayStation, and Xbox, as well as [Ubisoft's The Division 2 status page](https://www.ubisoft.com/en-us/game/the-division/the-division-2/status), its linked status widget, and Ubisoft's [maintenance notice](https://www.ubisoft.com/en-us/help/article/000117826). The endpoint is enabled by default in compose and is the source of explicit per-platform states; it sends Ubisoft's public `Ubi-AppId` request header. The static status legend is never treated as a live state. The API's `interrupted` status is treated as Maintenance only when Ubisoft also sets `isMaintenance: true`; otherwise it is treated as an outage. Maintenance notices are re-read on every poll; explicit timezones are normalized to UTC, while unlabelled times are marked `timezone_unverified` and never drive a timed state transition. An expected end time does not count as recovery: if it passes without a live operational response or explicit completion notice, the dashboard remains **Verifying / Potentially Extended** and does not send an Online alert. The app uses **Unknown / Unverified** when it cannot confirm any state.

The request URL can be overridden by setting `UBISOFT_STATUS_API_URL` in Portainer. Leave it unset to use the verified default. The monitor records HTTP status, content type, parse result, and per-platform state in `/health`; it does not infer a live state from legend labels.

## Deploy in Portainer

1. Put this folder on the server, or add it to a Git repository that Portainer can deploy.
2. In Portainer, choose **Stacks** → **Add stack**. Select this folder or repository and use compose.yaml.
3. Add a strong WEB_PASSWORD environment variable in the stack settings. WEB_USERNAME defaults to admin; you can change it. The stack will not start without WEB_PASSWORD.
4. Deploy the stack. Open http://SERVER-IP:3274 (or the host port set with PORT) and sign in with those credentials.
5. Choose the interval, select which status changes should trigger alerts, choose a notification method, enter the delivery settings, and save. Online (Operational) is selected by default to preserve the original recovery alert behaviour.

The named division2-status-data volume stores settings and last status across restarts. The web page uses HTTP Basic Authentication. Put it behind HTTPS before exposing it to the public internet.

## Health and diagnostics

Open `http://SERVER-IP:3274/health` on a local or Tailscale connection and sign in with the Web App credentials. The endpoint reports the current state, reason/provenance, per-source poll times, HTTP status, safe response headers, parse result, empty-payload counts, and recent state transitions. It does not return cookies, authorization headers, or tokens. The monitor uses the configured interval while Online, switches to three-minute checks during Maintenance, Problems, or Outage, and restores the configured interval when Online is confirmed. It keeps the faster checks while verifying recovery after an outage or while the last confirmed state remains non-Online.

## Android companion app

The Android app (version 2.0) connects to this Web App; it does not connect to Portainer. Download the single-file `TheDivision2StatusWatch-2.0.apk` from the [GitHub Releases page](https://github.com/marxdrive/The-Division-2-Status-Watch/releases/latest). Install it on the phone, open **Connection**, and enter the same Web App address, username, and password used in a browser. For example, use `http://SERVER-IP:3274` while the phone is on your home network.

The app saves the server address and username on the device and protects the saved password with Android Keystore. The Web App must be reachable from the phone. Use HTTPS when connecting over an untrusted network; Android's saved-password protection does not encrypt the password while it travels over plain HTTP.

## Stream Deck plugin

The Windows Stream Deck plugin (version 1.0.2.0) displays the Web App's current status and lets you run **Check now** from a key. Download `thedivision2statuswatch.streamdeck.streamDeckPlugin` from the [GitHub Releases page](https://github.com/marxdrive/The-Division-2-Status-Watch/releases/latest) and open it to install. It requires Stream Deck 7.1 or newer.

Add **The Division 2 Status Watch → Server Status** to a key. In its settings, enter the Web App address and WEB_USERNAME/WEB_PASSWORD, choose a 15, 30, or 60 second display refresh, use **Test connection**, and save. The refresh only reads the Web App's current status; it does not change the Web App's Ubisoft check interval. Pressing the key runs a real status check and may send a notification if that check finds a selected status change. The plugin needs network access to the Web App from the computer running Stream Deck. Use HTTPS over untrusted networks.

## Gotify push notifications

Choose **Gotify push**, enter your Gotify server URL, and paste an application token from an application created in Gotify. Select **Send test push** to check the setup before saving; the test uses the values currently entered and does not change your saved settings. If the token field is blank, the saved token is used. The app posts selected status notifications to Gotify's message endpoint with the token in the X-Gotify-Key header. You can use a server URL with a reverse-proxy base path, or paste a URL ending in /message. Gotify priority ranges from 0 to 10; the default of 5 produces a sound in the Gotify Android app. Install and connect the Gotify app on your phone to receive push notifications.

See Gotify's [push message instructions](https://gotify.net/docs/pushmsg) and [priority guide](https://gotify.net/docs/priority) for creating application tokens and choosing notification behaviour.

## Email notifications

Use your mail provider's SMTP server, port, and connection security setting. Common combinations are STARTTLS on port 587 or SSL/TLS on port 465. Enter the sender address accepted by that provider. An SMTP app password may be required instead of the account password.

## WhatsApp notifications

WhatsApp alerts use Meta's WhatsApp Cloud API directly. In the app, enter your international WhatsApp number, the WhatsApp Phone Number ID from your Meta developer dashboard, and a Meta access token with WhatsApp Business messaging permission.

The app sends approved template messages. Create and approve a template in your WhatsApp Business account, then enter its name and language code (for example, `en_US`). Its body must have two placeholders: `{{1}}` for the reported status and `{{2}}` for the Ubisoft status page URL. See Meta's [Cloud API overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/) and [template documentation](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/).

When upgrading from the previous WhatsApp setup, the saved recipient number is kept, but the old provider credentials are removed. Enter the Meta Phone Number ID, access token, and approved template details before selecting WhatsApp and saving.

## Behavior

- The first successful check records a baseline and does not send an alert.
- Select any combination of Online (Operational), Maintenance, Problems, and Outage. A notification is sent once when Ubisoft changes to a selected status; staying in that status does not repeat the alert.
- Online (Operational) is selected by default, matching the previous recovery notification behaviour.
- Checks use the configured interval while Online and switch to every three minutes during Maintenance, Problems, or Outage. The user's saved interval is restored once Online returns.
- WhatsApp delivery uses Meta's Cloud API directly and sends approved template messages.
- The static status legend is never treated as a live status.
- Maintenance notices with an explicit timezone are normalized to UTC. Unlabelled times remain unverified and do not drive timed state changes.
- Passing an expected maintenance end time changes Maintenance to Verifying / Potentially Extended; it does not mark the game Online or send an Online notification.
- Online is reported only when a live source explicitly reports operational status or Ubisoft's notice explicitly confirms completion. Missing or unreadable source data shows Unknown / Unverified.
- Every observed state transition is recorded with its previous state, new state, source, UTC timestamp, and reason.
- Notification credentials are stored in the persistent Docker volume and are not returned to the browser after saving.
- The monitor reports what Ubisoft's page publishes; it cannot verify connectivity from a particular player's device or platform.

