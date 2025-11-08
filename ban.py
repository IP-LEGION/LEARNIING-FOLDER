#!/usr/bin/env python3
import os
import time
import smtplib
import ssl
import sys
from email.message import EmailMessage
from colorama import Fore, Style, init
from dotenv import load_dotenv
from pathlib import Path

# Initialize colorama and dotenv
init(autoreset=True)
load_dotenv()

# Files
perm_file = "perm_ban.txt"
temp_file = "temp_ban.txt"
log_file = "reporter.log"

# Credentials from .env
sender_email = os.getenv("GMAIL_ADDRESS")
password = os.getenv("GMAIL_PASSWORD")

# Default support recipients. You can edit this list in the script or load from a file.
support_emails = [
    "support@whatsapp.com",
    "abuse@support.whatsapp.com",
    "privacy@support.whatsapp.com",
    "terms@support.whatsapp.com",
    "accessibility@support.whatsapp.com"
]

# Safety limits
MAX_RECIPIENTS_PER_RUN = 20        # hard cap on how many support addresses will be emailed in one run
MAX_EMAILS_PER_RECIPIENT = 1       # only one email per recipient per run
MIN_DELAY_SECONDS = 1              # minimum delay between sends
MAX_DELAY_SECONDS = 10             # max delay allowed

# Helper functions
def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    with open(log_file, "a") as f:
        f.write(f"[{ts}] {msg}\n")

def banner():
    print(f"{Fore.CYAN}\n===[ REPORT HELPER v1 ]==={Style.RESET_ALL}")
    print(Fore.YELLOW + "Simple, safe tool. Use for legitimate reports only.\n" + Style.RESET_ALL)

def is_banned(number):
    if os.path.exists(perm_file):
        with open(perm_file, "r") as f:
            if number in f.read().splitlines():
                return "permanent"
    if os.path.exists(temp_file):
        with open(temp_file, "r") as f:
            for line in f:
                if line.startswith(number + ","):
                    unban_time = int(line.strip().split(",")[1])
                    if time.time() < unban_time:
                        return "temporary"
    return None

def simulate_reports(number, total):
    # Keep this purely cosmetic. No network activity here.
    print(f"\n⚙️ Processing simulated {total} report actions for {number} (simulation only)...")
    for i in range(1, total + 1):
        print(f"{Fore.RED}Sending simulated report {i}/{total} to support (local simulation).")
        time.sleep(0.05)
    print(f"{Fore.GREEN}Simulation complete for {number}.\n")

def save_perm_ban(number):
    Path(perm_file).parent.mkdir(parents=True, exist_ok=True)
    with open(perm_file, "a") as f:
        f.write(number + "\n")

def save_temp_ban(number, duration_seconds):
    unban_time = int(time.time() + duration_seconds)
    Path(temp_file).parent.mkdir(parents=True, exist_ok=True)
    with open(temp_file, "a") as f:
        f.write(f"{number},{unban_time}\n")

def check_temp_expiry():
    if not os.path.exists(temp_file):
        return
    with open(temp_file, "r") as f:
        lines = f.readlines()
    active = []
    for line in lines:
        number, unban_time = line.strip().split(",")
        if time.time() < int(unban_time):
            active.append(line)
        else:
            print(f"{Fore.GREEN}✅ Temporary ban expired for {number}.")
            log(f"Temp ban expired: {number}")
    with open(temp_file, "w") as f:
        f.writelines(active)

def prompt_confirm(message):
    answer = input(f"{message} (y/N): ").strip().lower()
    return answer == "y"

def build_report_message(sender, to_email, target_number, reason):
    msg = EmailMessage()
    msg["Subject"] = f"Report: WhatsApp number {target_number}"
    msg["From"] = sender
    msg["To"] = to_email
    body = (
        f"Hello Support Team,\n\n"
        f"I am reporting the following WhatsApp number for investigation:\n\n"
        f"Number: {target_number}\n\n"
        f"Reason:\n{reason}\n\n"
        f"Please review and take action if the account violates your terms.\n\n"
        f"Regards,\nAutomated Reporter\n"
    )
    msg.set_content(body)
    return msg

def send_mail_smtp_ssl(sender, pwd, recipient, message):
    context = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(sender, pwd)
            server.send_message(message)
        return True, None
    except Exception as e:
        return False, str(e)

def send_report_email(target_number, reason, recipients, attempts=1, delay_seconds=2):
    """
    Sends at most attempts emails per recipient, but safety caps are applied.
    recipients: list of recipient emails
    attempts: how many identical emails per recipient (capped)
    delay_seconds: delay between sends (bounded)
    """
    if not sender_email or not password:
        print(f"{Fore.RED}Error: GMAIL_ADDRESS or GMAIL_PASSWORD not set in .env.")
        log("Missing credentials, abort.")
        return

    # Sanitize and enforce limits
    recipients = [r.strip() for r in recipients if r.strip()]
    if len(recipients) == 0:
        print(f"{Fore.RED}No recipients provided.")
        return

    if len(recipients) > MAX_RECIPIENTS_PER_RUN:
        print(f"{Fore.RED}Recipient count exceeds safety cap ({MAX_RECIPIENTS_PER_RUN}). Truncating.")
        recipients = recipients[:MAX_RECIPIENTS_PER_RUN]

    attempts = max(1, min(attempts, MAX_EMAILS_PER_RECIPIENT))
    delay_seconds = max(MIN_DELAY_SECONDS, min(delay_seconds, MAX_DELAY_SECONDS))

    print(f"{Fore.YELLOW}About to send {attempts} email(s) to each of {len(recipients)} recipient(s).")
    print(f"{Fore.YELLOW}Total messages planned: {attempts * len(recipients)}")
    if not prompt_confirm("Proceed with sending these messages? Confirm only if this is a legitimate report"):
        print("Cancelled by user.")
        return

    sent_count = 0
    for recip in recipients:
        for i in range(attempts):
            msg = build_report_message(sender_email, recip, target_number, reason)
            ok, err = send_mail_smtp_ssl(sender_email, password, recip, msg)
            if ok:
                sent_count += 1
                print(f"{Fore.GREEN}Sent to {recip} ({sent_count}/{attempts * len(recipients)})")
                log(f"Sent report to {recip} for {target_number}")
            else:
                print(f"{Fore.RED}Failed to send to {recip}: {err}")
                log(f"Failed to send to {recip}: {err}")
            time.sleep(delay_seconds)
    print(f"{Fore.CYAN}Done. Sent {sent_count} messages.")
    log(f"Run finished. target={target_number}, recipients={len(recipients)}, sent={sent_count}")

# ---- Menu and actions (safe) ----
def ban_permanent():
    number = input("Enter target number: ").strip()
    if is_banned(number):
        print(f"{Fore.RED}{number} is already {is_banned(number)} banned.")
        return
    if not prompt_confirm(f"Add {number} to permanent ban list?"):
        print("Action cancelled.")
        return

    try:
        reports = int(input("Enter simulated report count (used only for simulation): ").strip())
    except ValueError:
        print("Invalid input.")
        return

    simulate_reports(number, reports)
    save_perm_ban(number)
    print(f"{Fore.RED}{number} saved to permanent ban list.")
    reason = input("Enter reason text for the report email (short): ").strip() or "Violation of terms"
    # Send one email to each support address, safely
    send_report_email(target_number=number, reason=reason, recipients=support_emails, attempts=1, delay_seconds=2)

def ban_temporary():
    number = input("Enter target number: ").strip()
    if is_banned(number):
        print(f"{Fore.RED}{number} is already {is_banned(number)} banned.")
        return
    if not prompt_confirm(f"Temporarily ban {number}?"):
        print("Action cancelled.")
        return
    try:
        minutes = int(input("Enter ban duration in minutes: ").strip())
        reports = int(input("Enter simulated report count (simulation only): ").strip())
    except ValueError:
        print("Invalid input.")
        return
    simulate_reports(number, reports)
    save_temp_ban(number, minutes * 60)
    print(f"{Fore.YELLOW}{number} temporarily banned for {minutes} minutes.")
    reason = input("Enter reason text for the report email (short): ").strip() or f"Temporary issue reported for {minutes} minutes"
    send_report_email(target_number=number, reason=reason, recipients=support_emails, attempts=1, delay_seconds=2)

def unban_permanent():
    number = input("Enter number to unban from permanent: ").strip()
    if os.path.exists(perm_file):
        with open(perm_file, "r") as f:
            lines = f.readlines()
        with open(perm_file, "w") as f:
            for line in lines:
                if line.strip() != number:
                    f.write(line)
        print(f"{Fore.GREEN}{number} unbanned from permanent.")
        log(f"Unbanned permanent: {number}")
    else:
        print("No permanent ban file found.")

def unban_temporary():
    number = input("Enter number to unban from temporary: ").strip()
    if os.path.exists(temp_file):
        with open(temp_file, "r") as f:
            lines = f.readlines()
        with open(temp_file, "w") as f:
            for line in lines:
                if not line.startswith(number + ","):
                    f.write(line)
        print(f"{Fore.GREEN}{number} unbanned from temporary.")
        log(f"Unbanned temporary: {number}")
    else:
        print("No temporary ban file found.")

def view_banned():
    print(f"\n{Fore.RED}PERMANENT BANS:")
    if os.path.exists(perm_file):
        with open(perm_file, "r") as f:
            content = f.read().strip()
            print(content or "None")
    else:
        print("None")

    print(f"\n{Fore.MAGENTA}TEMPORARY BANS:")
    if os.path.exists(temp_file):
        with open(temp_file, "r") as f:
            for line in f:
                number, unban_time = line.strip().split(",")
                remaining = int(unban_time) - int(time.time())
                if remaining > 0:
                    mins = remaining // 60
                    print(f"{number} — {mins} min left")
    else:
        print("None")

# ---- Main loop ----
def main_loop():
    while True:
        check_temp_expiry()
        banner()
        print(f"{Fore.BLUE}1) Ban Permanent")
        print(f"{Fore.BLUE}2) Ban Temporary")
        print(f"{Fore.BLUE}3) Unban Permanent")
        print(f"{Fore.BLUE}4) Unban Temporary")
        print(f"{Fore.BLUE}5) View Banned Numbers")
        print(f"{Fore.BLUE}6) Exit")
        choice = input(f"\n{Fore.RED}Choose [1-6]: ").strip()
        if choice == "1":
            ban_permanent()
        elif choice == "2":
            ban_temporary()
        elif choice == "3":
            unban_permanent()
        elif choice == "4":
            unban_temporary()
        elif choice == "5":
            view_banned()
        elif choice == "6":
            print(f"{Fore.CYAN}Exiting.")
            break
        else:
            print(f"{Fore.RED}Invalid choice.")
        time.sleep(1)

if __name__ == "__main__":
    try:
        main_loop()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        sys.exit(0)
