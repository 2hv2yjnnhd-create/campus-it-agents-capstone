# Campus VPN (GlobalProtect)
Category: Network | Audience: Faculty, Staff, Graduate Students | Owner: Network Services

## Who needs the VPN
The VPN is needed to reach restricted resources from off campus: the HR and finance systems, departmental file shares (`\\files.ridgeview.edu`), research servers and licensed library databases that do not support single sign-on. Most services (email, LMS, student portal) do NOT need the VPN.

## Setup
1. Download the GlobalProtect client from https://vpn.ridgeview.edu.
2. Portal address: `vpn.ridgeview.edu`.
3. Sign in with NetID and password, then approve the MFA prompt.

## Troubleshooting
- **"Authentication failed"**: confirm your password works at https://password.ridgeview.edu. If you recently changed it, wait 15 minutes for sync.
- **VPN keeps disconnecting**: sessions time out after 12 hours or 2 hours idle. Frequent drops under 5 minutes usually mean an unstable home network; try a wired connection. If drops continue, IT can review VPN gateway logs for your account.
- **Connected but cannot reach file share**: map the drive using the full path `\\files.ridgeview.edu\dept` and make sure you are a member of the department group.
- **Undergraduate students** do not have VPN access by default. A faculty sponsor must request access for course or research needs.

## Security
Do not share VPN sessions or credentials. Split tunneling is enabled: only campus traffic goes through the VPN.
