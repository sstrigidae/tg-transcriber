# tg-transcriber

A free Telegram bot that turns voice messages into text. You forward it a voice note, an audio file or a round video note, and it replies with the transcription.

- **Speech-to-text:** the [Groq](https://console.groq.com) Whisper API (`whisper-large-v3`, free tier)
- **Bot framework:** [aiogram 3](https://docs.aiogram.dev), using long polling, so you need no domain, HTTPS or open ports
- **Hosting:** an Oracle Cloud Always Free VM running Docker, so it costs $0

The default language is Ukrainian (`TRANSCRIBE_LANGUAGE=uk`). Set it to empty to have the language detected automatically.

## 1. Get the tokens
1. In Telegram, open **@BotFather**, send `/newbot` and follow the prompts. Copy the **bot token**.
2. Sign up at https://console.groq.com, then go to **API Keys** and create a key. Copy it.

## 2. Run locally (Windows)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then fill in BOT_TOKEN and GROQ_API_KEY
python -m bot.main
```
Forward a voice message to your bot and you should get the text back.

## Grab a VM with the retry script (when Oracle is out of capacity)
[scripts/oci_grab_instance.py](scripts/oci_grab_instance.py) keeps trying to create the VM, by default every 60 seconds. It tries **A1.Flex (ARM)** first, then **E2.1.Micro (AMD)**, and stops as soon as one is created. Then it prints the VM's public IP.

**One-time setup (Windows):**
1. **SSH key** (skip this if you already have `C:\Users\<you>\.ssh\id_ed25519.pub`):
   ```powershell
   ssh-keygen -t ed25519
   ```
2. **Oracle API key:** in the Oracle Console, click the profile icon (top right) and go to **My profile → API keys → Add API key → Generate API key pair**.
   - Download the **private key** and save it as `C:\Users\<you>\.oci\oci_api_key.pem`.
   - Click **Add**, then copy the **Configuration file preview** into `C:\Users\<you>\.oci\config` (no file extension).
   - In that file, set `key_file=C:\Users\<you>\.oci\oci_api_key.pem`.
3. **A public subnet:** if you haven't made one, go to **Networking → Virtual cloud networks → Start VCN Wizard → Create VCN with Internet Connectivity** and accept the defaults.
4. **Install the dependencies:**
   ```powershell
   .venv\Scripts\pip install -r scripts\requirements.txt
   ```

**Run it:**
```powershell
.venv\Scripts\python scripts\oci_grab_instance.py --ssh-key $HOME\.ssh\id_ed25519.pub --notify-chat-id <your Telegram user ID>
```
- `--notify-chat-id` is optional. With it, your bot messages you once the VM is ready. Send `/start` to the bot first, and get your user ID from @userinfobot.
- `--shapes micro` tries only the AMD Micro shape, and `--shapes a1` only ARM.
- Stop it any time with Ctrl+C. Running it twice is safe, because it skips creation if an instance named `tg-transcriber` already exists.
- Leave it running overnight. Keep your PC awake while plugged in with `powercfg /change standby-timeout-ac 0`, and when done restore sleep with `powercfg /change standby-timeout-ac 30`.

**After you get the VM:** upgrade the account to **Pay As You Go** under **Billing → Upgrade and Manage Payment**, and set a budget alert. Always Free resources stay $0, and the upgrade stops Oracle from reclaiming the VM when it is idle. Also, never click **Stop** on the VM. Reboot is fine, but a stopped VM may not get capacity again.

## Use it in a group chat
The bot automatically transcribes **every voice message and round video** in the group and replies to each one with the text. Audio files and music are ignored.

1. In **@BotFather**, send `/setprivacy`, choose your bot and pick **Disable**. Otherwise bots in groups only see commands, not voice messages.
2. Add the bot to the group. If it was already in the group, **remove it and add it again**, because the privacy change only applies after re-adding. Making the bot an admin also works.
3. If you've set `ALLOWED_USER_IDS`, send `/id` in the group and add the chat ID it shows (a negative number) to `ALLOWED_CHAT_IDS` in `.env`. Then restart the bot. Without this, only voices from listed users are transcribed.

Every voice in the group uses your Groq free quota, so for busy groups check the limits at the bottom of this README.

## 3. Deploy to Oracle Cloud Always Free
1. Sign up at https://www.oracle.com/cloud/free/. A card is needed for identity verification only, and Always Free resources are never charged.
2. Go to **Compute → Instances → Create instance**:
   - Image: **Ubuntu 24.04**
   - Shape: **VM.Standard.E2.1.Micro** (AMD) or **VM.Standard.A1.Flex** (ARM, 1 OCPU / 6 GB is plenty). Both are labelled "Always Free".
   - Upload or generate an SSH key, then create the instance and copy its **public IP**.
   - You don't need to open any ports, because the bot only makes outgoing connections.
   - If you get **"Out of host capacity"**, use the retry script below.
3. Connect to the VM and install Docker:
   ```bash
   ssh ubuntu@<PUBLIC_IP>
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && exit   # log out and back in again
   ```
4. Get the code and set up the secrets:
   ```bash
   ssh ubuntu@<PUBLIC_IP>
   git clone <your-repo-url> tg-transcriber && cd tg-transcriber
   cp .env.example .env && nano .env      # fill in BOT_TOKEN and GROQ_API_KEY
   ```
5. Start it:
   ```bash
   docker compose up -d --build
   docker compose logs -f                 # Ctrl+C stops following the logs
   ```
   `restart: unless-stopped` keeps the bot running after crashes and VM reboots.

### Update after code changes
```bash
cd tg-transcriber && git pull && docker compose up -d --build
```

> ⚠️ Run only **one** copy of the bot at a time. If it is running both locally and on the VM, Telegram returns a `Conflict: terminated by other getUpdates request` error.

## Configuration (`.env`)
| Variable | Required | Description |
|---|---|---|
| `BOT_TOKEN` | yes | Token from @BotFather |
| `GROQ_API_KEY` | yes | Groq API key |
| `ALLOWED_USER_IDS` | no | Comma-separated Telegram user IDs allowed to use the bot. If empty, anyone can use it. A blocked user is shown their ID by the bot. |
| `ALLOWED_CHAT_IDS` | no | Comma-separated group chat IDs where everyone's voices are transcribed. Get one with `/id` in the group. |
| `TRANSCRIBE_LANGUAGE` | no | ISO-639-1 language hint, `uk` by default. Empty means auto-detect. |
| `TRANSCRIBE_PROMPT` | no | Example text in the style you want. Whisper imitates its spelling and punctuation, and recognises any names or terms it mentions. The default is a short Ukrainian sentence. Set it to empty to turn this off. |
| `GROQ_MODEL` | no | `whisper-large-v3` (default, most accurate) or `whisper-large-v3-turbo` (faster, a bit less accurate) |

## Limits
- Telegram bots can download files up to **20 MB**, so larger files are rejected with a message.
- The Groq free tier has hourly and daily limits on audio seconds, which is plenty for personal use. Check the current numbers at https://console.groq.com/settings/limits.
