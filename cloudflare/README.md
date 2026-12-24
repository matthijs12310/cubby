# A short address for your dashboard

`cubby.<your name>.workers.dev` in place of the long address of Modal, and it stays in the address bar. It is a very small program in your own free Cloudflare account that passes everything on. You can also give it a domain that you have at Cloudflare.

You need free accounts at Cloudflare and GitHub.

1. Press [**Deploy to Cloudflare**](https://deploy.workers.cloudflare.com/?url=https://github.com/matthijs12310/cubby/tree/main/cloudflare).
2. Paste the address of your dashboard at `CUBBY`, and press **Create and deploy**.
3. Open the new address and log in.

Friends links and Railway settings that you copy there have the short address too. The old address keeps working.

## Good to know

- Cloudflare gives 100,000 requests a day for free. A console that is open uses about 3,000 an hour.
- It makes a copy of this folder in your GitHub account. You can make that private.
- Everything goes through Cloudflare, also your passphrase and the screen of a desktop.
- After six wrong passphrases Cubby makes that visitor wait 5 minutes. Through Cloudflare it can not tell visitors apart, so then everyone waits. The old address still works.
- Passkeys do not work on this address, only on the one of Modal. With a passkey the passphrase is off, so then you can't log in here. Pick one of the two: this short address, or passkeys.
- It is only for the website. Players join their server directly.
