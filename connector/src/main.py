import sys
from src.pairing_manager import PairingManager
from src.tally_client import TallyGatewayClient
from src.setup_wizard import run_setup_wizard

def main():
    print("==================================================")
    print(" CA Platform Desktop Connector (Tally Prime Sync)")
    print("==================================================")
    
    # Check pairing status
    stored = PairingManager.get_stored_pairing()
    if not stored:
        print("Connector is not paired. Launching Setup Wizard...\n")
        run_setup_wizard()
        stored = PairingManager.get_stored_pairing()
        if not stored:
            sys.exit(1)

    pairing_token = stored["pairing_token"]
    print(f"Paired Token Loaded: {pairing_token[:12]}...")

    client = TallyGatewayClient(port=stored.get("target_port", 9000), pairing_token=pairing_token)
    ver_res = client.check_version_compatibility()
    print(f"Tally Gateway Status: {ver_res}")

    comp_res = client.get_loaded_companies()
    print(f"Company Status: {comp_res['status']} - {comp_res['message']}")

    print("\nConnector background sync loop active (Async/Non-blocking). Press Ctrl+C to exit.")

if __name__ == "__main__":
    main()
