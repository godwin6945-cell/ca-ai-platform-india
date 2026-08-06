# Code Signing & Multi-User Server Architecture Guidelines

## Code Signing & Release Verification

All compiled Windows executables (`TallyDesktopConnector.exe`) produced via PyInstaller **must be digitally signed** using a valid EV Code Signing Certificate prior to distribution.

### Signing Instructions (Windows SDK / SignTool)
```powershell
# Sign the generated executable
Signtool sign /f "CA_Platform_CodeSigningCert.pfx" /p "YOUR_CERT_PASSWORD" /tr http://timestamp.digicert.com /td sha256 .\dist\TallyDesktopConnector.exe
```

### Auto-Update Security Policy
1. The Desktop Connector will **only** accept auto-updates delivered via HTTPS from approved India-region release endpoints (`ap-south-1` / `asia-south1`).
2. Downloaded updates are verified against the signed release public key signature before execution.
3. Unsigned binaries will be automatically blocked and reported as security anomalies.

---

## Multi-User TallyPrime Server Deployment Architecture

The Desktop Connector is designed to operate seamlessly in both single-desktop and shared **TallyPrime Server** environment topologies:

```
+-----------------------------------------------------------------------+
|                       TallyPrime Server Host                          |
|                                                                       |
|  [ Tally Server Engine ] <---> [ Tally XML Gateway (Port 9000) ]     |
|                                            ^                          |
|                                            | (Localhost IPC)          |
|                                            v                          |
|                             [ CA Desktop Connector Client ]           |
+-----------------------------------------------------------------------+
                                             |
                                     (Secure HTTPS API)
                                             v
                             [ Multi-Tenant Cloud Backend ]
                                 (Scoped by firm_id & 
                                  client_company_id)
```

### Key Multi-User Design Principles:
1. **Single Connector Instance per Server**: A single Desktop Connector service running on the TallyPrime Server host handles sync for all active company ledgers exposed by Tally.
2. **Multi-Tenant Scoping**: All transactions and voucher payload requests map to specific `firm_id` and `client_company_id` credentials from Prompt 2.
3. **Idempotency Guarantee**: Multiple users or articles accessing different client companies in Tally Server are assigned client-generated GUID idempotency keys. Repeated sync operations cannot result in duplicate voucher creation.
