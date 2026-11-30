"""
Keep trying to create an Oracle Cloud Always Free VM until capacity frees up.

Each round it tries the shapes in order (ARM A1.Flex first, then AMD E2.1.Micro),
waits --interval seconds on "Out of host capacity", and stops as soon as one VM is
created, printing its public IP. Optionally pings you on Telegram via the bot.

Setup: see "Grab a VM with the retry script" in README.md.
Run:   .venv\\Scripts\\python scripts\\oci_grab_instance.py --ssh-key %USERPROFILE%\\.ssh\\id_ed25519.pub
"""
import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

import oci  # type: ignore[import-untyped]

SHAPES = {
    "a1": ("VM.Standard.A1.Flex", True),     # (shape, is_flex)
    "micro": ("VM.Standard.E2.1.Micro", False),
}


def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def notify_telegram(chat_id: str | None, text: str) -> None:
    if not chat_id:
        return
    try:
        from dotenv import load_dotenv
        load_dotenv()
        token = os.environ["BOT_TOKEN"]
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=15)
    except Exception as e:
        log(f"Telegram notification failed: {e}")


def find_image(compute, compartment_id: str, shape: str) -> str:
    images = oci.pagination.list_call_get_all_results(
        compute.list_images,
        compartment_id,
        operating_system="Canonical Ubuntu",
        operating_system_version="24.04",
        shape=shape,
        sort_by="TIMECREATED",
        sort_order="DESC",
    ).data
    # Prefer the regular image over "Minimal" variants.
    images.sort(key=lambda i: "Minimal" in i.display_name)
    if not images:
        sys.exit(f"No Ubuntu 24.04 image found for {shape}")
    log(f"{shape}: image {images[0].display_name}")
    return images[0].id


def find_public_subnet(network, compartment_id: str) -> str:
    subnets = oci.pagination.list_call_get_all_results(
        network.list_subnets, compartment_id, lifecycle_state="AVAILABLE"
    ).data
    public = [s for s in subnets if not s.prohibit_public_ip_on_vnic]
    if not public:
        sys.exit(
            "No public subnet found. Create one: Networking → Virtual cloud networks → "
            "Start VCN Wizard → 'Create VCN with Internet Connectivity'."
        )
    log(f"Subnet: {public[0].display_name} ({public[0].cidr_block})")
    return public[0].id


def existing_instance(compute, compartment_id: str, name: str):
    for inst in oci.pagination.list_call_get_all_results(compute.list_instances, compartment_id).data:
        if inst.display_name == name and inst.lifecycle_state not in ("TERMINATED", "TERMINATING"):
            return inst
    return None


def public_ip(compute, network, compartment_id: str, instance_id: str) -> str | None:
    for att in compute.list_vnic_attachments(compartment_id, instance_id=instance_id).data:
        vnic = network.get_vnic(att.vnic_id).data
        if vnic.public_ip:
            return vnic.public_ip
    return None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console defaults to cp1252
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ssh-key", required=True, help="Path to your SSH *public* key (.pub)")
    p.add_argument("--shapes", default="a1,micro", help="Order to try, comma-separated: a1, micro (default: a1,micro)")
    p.add_argument("--ocpus", type=float, default=1, help="A1.Flex OCPUs (free up to 4)")
    p.add_argument("--memory", type=float, default=6, help="A1.Flex memory in GB (free up to 24)")
    p.add_argument("--interval", type=int, default=60, help="Seconds between rounds (default 60)")
    p.add_argument("--name", default="tg-transcriber", help="Instance display name")
    p.add_argument("--subnet-id", help="Public subnet OCID (default: auto-detect)")
    p.add_argument("--compartment-id", help="Compartment OCID (default: tenancy root)")
    p.add_argument("--profile", default="DEFAULT", help="Profile in ~/.oci/config")
    p.add_argument("--notify-chat-id", help="Your Telegram user ID: the bot messages you when done")
    args = p.parse_args()

    with open(os.path.expanduser(os.path.expandvars(args.ssh_key))) as f:
        ssh_pub = f.read().strip()
    if not ssh_pub.startswith(("ssh-", "ecdsa-")):
        sys.exit("--ssh-key must be a PUBLIC key (the .pub file)")

    config = oci.config.from_file(profile_name=args.profile)
    oci.config.validate_config(config)
    compartment = args.compartment_id or config["tenancy"]

    no_retry = oci.retry.NoneRetryStrategy()
    compute = oci.core.ComputeClient(config, retry_strategy=no_retry)
    network = oci.core.VirtualNetworkClient(config)
    identity = oci.identity.IdentityClient(config)

    if inst := existing_instance(compute, compartment, args.name):
        log(f"Instance '{args.name}' already exists ({inst.lifecycle_state}). Nothing to do.")
        return

    ads = [ad.name for ad in identity.list_availability_domains(compartment).data]
    subnet_id = args.subnet_id or find_public_subnet(network, compartment)
    plan = []
    for key in args.shapes.split(","):
        shape, is_flex = SHAPES[key.strip()]
        plan.append((shape, is_flex, find_image(compute, compartment, shape)))
    log(f"Availability domains: {', '.join(ads)}")
    log(f"Trying every {args.interval}s until a VM is created. Ctrl+C to stop.")

    attempt = 0
    while True:
        attempt += 1
        for shape, is_flex, image_id in plan:
            for ad in ads:
                details = oci.core.models.LaunchInstanceDetails(
                    compartment_id=compartment,
                    availability_domain=ad,
                    display_name=args.name,
                    shape=shape,
                    shape_config=(
                        oci.core.models.LaunchInstanceShapeConfigDetails(ocpus=args.ocpus, memory_in_gbs=args.memory)
                        if is_flex else None
                    ),
                    source_details=oci.core.models.InstanceSourceViaImageDetails(image_id=image_id),
                    create_vnic_details=oci.core.models.CreateVnicDetails(subnet_id=subnet_id, assign_public_ip=True),
                    metadata={"ssh_authorized_keys": ssh_pub},
                )
                try:
                    inst = compute.launch_instance(details).data
                except oci.exceptions.ServiceError as e:
                    if e.status == 429:
                        log(f"#{attempt} {shape}: rate-limited, backing off")
                        time.sleep(args.interval * 2)
                    elif e.status >= 500 or "capacity" in (e.message or "").lower():
                        log(f"#{attempt} {shape} @ {ad.split(':')[-1]}: {e.message.strip()}")
                    else:
                        log(f"Fatal error from Oracle ({e.status} {e.code}): {e.message}")
                        sys.exit(1)
                    continue
                except Exception as e:  # network hiccup etc.
                    log(f"#{attempt} {shape}: {e!r}")
                    continue

                log(f"🎉 Created {shape}! Waiting for it to boot…")
                inst = oci.wait_until(compute, compute.get_instance(inst.id), "lifecycle_state", "RUNNING",
                                      max_wait_seconds=900).data
                ip = public_ip(compute, network, compartment, inst.id)
                msg = f"Oracle VM ready: {shape}\nssh ubuntu@{ip}"
                log(msg)
                notify_telegram(args.notify_chat_id, msg)
                return
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped.")
