import sys
import time
from src.pairing_manager import PairingManager
from src.tally_client import TallyGatewayClient

def run_setup_wizard():
    print("=================================================================")
    print(" Tally Prime Connector Setup & Connectivity Wizard (Release 4.0+)")
    print("=================================================================")
    print("\nSTEP 1: Checking Local Gateway Configuration...")
    print("Enabling Tally HTTP Gateway:")
    print(" - Open TallyPrime -> Press F1 (Help) -> Settings -> Connectivity")
    print("   OR Press F12 -> Configure -> Data Synchronization / Connectivity")
    print(" - Set 'Enable ODBC/HTTP Gateway' to 'Yes' or 'Both'")
    print(" - Set 'Port' to 9000 (Default)")
    
    input("\nPress ENTER after configuring TallyPrime to perform port scan...")

    print("\nSTEP 2: Executing OS-Level Port Scan & Security Check...")
    scan_res = PairingManager.perform_localhost_port_scan(9000)
    print(f" Port 9000 Localhost Reachable: {scan_res['is_reachable_on_localhost']}")
    print(f" Port 9000 Strictly Localhost Bound: {scan_res['is_strictly_localhost_bound']}")
    print(f" Security Check Result: {scan_res['status']}")

    if not scan_res['is_reachable_on_localhost']:
        print("\n[ERROR] Port 9000 is not reachable on localhost. Ensure TallyPrime is running and HTTP Gateway is enabled.")
        return

    if not scan_res['is_strictly_localhost_bound']:
        print("\n[WARNING] Port 9000 is exposed to external network interfaces! Please bind Tally gateway strictly to 127.0.0.1.")

    print("\nSTEP 3: Generating Secure Local Pairing Token...")
    token = PairingManager.generate_local_pairing_token()
    print(f" Generated Local Pairing Token: {token}")

    print("\nSTEP 4: Testing Connection & Version Compatibility...")
    client = TallyGatewayClient(port=9000, pairing_token=token)
    ver_info = client.check_version_compatibility()

    if not ver_info["compatible"]:
        print(f"\n[FAILURE] {ver_info['error']}")
        return

    print(f" [SUCCESS] Connected to Tally version: {ver_info['version']}")

    print("\nSTEP 5: Checking Open Companies...")
    comp_info = client.get_loaded_companies()
    if comp_info["status"] == "NO_COMPANY_LOADED":
        print(" [NOTICE] Tally is running but NO company is currently open/loaded.")
    else:
        print(f" [SUCCESS] Open Companies: {[c['name'] for c in comp_info['companies']]}")

    print("\n=================================================================")
    print(" Setup Complete! Tally Desktop Connector is paired and operational.")
    print("=================================================================")

if __name__ == "__main__":
    run_setup_wizard()
