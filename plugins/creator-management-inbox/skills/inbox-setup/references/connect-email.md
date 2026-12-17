# Connect your email (about 5 minutes, once)

Pick the section for the email you answer creators from. Every path is drafts only:
nothing is ever sent without you pressing send.

---

## Gmail or Google Workspace: Claude's Gmail connector

1. In the Claude app: **Settings -> Connectors -> Gmail -> Connect**, and sign in with
   the Gmail account you answer creators from. (Already connected? Skip this.)
   Work account and it's greyed out -> your admin approves Claude's Gmail connector
   for your company (`inbox it-note` writes the request).
2. Claude finds the address the connector is signed in as (a sent message) and asks
   you to confirm it, and notes the name its Gmail tools have in its tool list (the part
   before `create_draft`, like `mcp__claude_ai_Gmail__` or `mcp__8a12...__`).
3. In `settings.md`: `provider: connector`, `my_address: <that address>` and
   `connector_tools: <that name>`, so the guard knows those tools are mail.
   Connected mid-chat? Start a new chat (the app's **+**; terminal: `/exit`, then `claude`).
4. `inbox doctor` shows the connector address. Done.

How runs work: Claude reads mail with the connector and pipes each thread into
`inbox screen` (the checks for injected instructions and auto-replies); each draft
goes through `inbox approve` (every draft check) and is then saved with the
connector's `create_draft`, exactly as approved - the guard blocks anything else.
The connector also runs in Claude's scheduled and cloud sessions.

Company blocks Claude connectors, or you'd rather keep everything on your laptop ->
`connect-gmail.md` (your own small Google Cloud app, 15 minutes).

---

## Outlook, Microsoft 365, Hotmail, Live

You sign in on Microsoft's own page with a one-time code that Claude gets for you.
You never type your password into Claude, and you don't make up the code.

1. Claude sets `provider: outlook` in settings.md and runs `inbox auth`.
2. **Claude shows you a code** of about 8 letters and numbers, like `HKQ2Z7ME`, and a
   Microsoft page opens in your browser: **"Enter code"**. On a Mac the code is
   already copied. It works for about 15 minutes.
3. On that page: **paste the code -> Next**.
4. **Pick or sign in to the Outlook account** you answer creators from.
5. Microsoft asks **"Are you trying to sign in to Creator Management Inbox?"** ->
   **Continue**. Then it lists what the helper may do: read and write your mail (to
   read emails and save drafts), keep the connection, see your profile -> **Accept**.
6. The page says **"You have signed in... you may now close this window"**. Close it
   and tell Claude **"done"**. Claude runs `inbox auth --finish` and shows your address.

It asks for **Mail.ReadWrite** (read and save drafts), not **Mail.Send**: this
connection cannot send at all.

- **"Need admin approval"** (work account): send `inbox it-note`. Admins approve
  it in the Entra admin center -> Enterprise applications.
- **The code expired:** say "connect my Outlook" again for a new one.
- **"Unverified publisher":** normal on a personal account if it says fluencrs.com: continue.
  If a company blocks it, IT approves "Creator Management Inbox" (Fluencrs) once
  (`inbox it-note`), or registers its own app and puts the Application (client) ID in `outlook_client_id:` in settings.md.

---

## Everything else: iCloud, Yahoo, AOL, GMX, WEB.DE, T-Online, Fastmail, Zoho, IONOS, mailbox.org, Posteo, Proton

These connect over IMAP, the standard every mail app uses, with an **app password**:
a separate password just for this, made in your email account's security settings.
Your normal password never goes here.

1. Make the app password (Claude opens the page for your provider; `inbox imap-login`
   prints it if the sign-in fails):
   - iCloud: appleid.apple.com -> Sign-In and Security -> App-Specific Passwords
   - Yahoo / AOL: Account security -> Generate app password
   - GMX / WEB.DE: Settings -> POP3/IMAP -> allow access, then an app password if
     two-factor is on
   - Fastmail, Zoho, mailbox.org: Settings -> Privacy & Security / Security -> App passwords
   - Proton: install and open **Proton Mail Bridge**, use the password it shows
2. Run `inbox imap-login you@example.com`. A password box opens (on a Mac) or the
   terminal asks; type the app password there - never in the chat.
   Unknown provider -> add `--host imap.yourprovider.com` (its help pages call it the
   "IMAP server").
3. In `settings.md`: `provider: imap`. `inbox whoami` shows your address. Done.

It reads without marking anything as read and saves drafts into your Drafts folder.
There is no sending connection at all.

---

## Disconnect at any time

`inbox disconnect` deletes the saved sign-in on this computer. Also remove the access
at the source: Claude's connector settings (Gmail), myaccount.microsoft.com ->
Privacy -> Apps (Outlook), or delete the app password (IMAP).
