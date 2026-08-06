import pytest
import http.server
import socketserver
import threading
from src.tally_xml_translator import TallyXmlTranslator
from src.pairing_manager import PairingManager
from src.tally_client import TallyGatewayClient

MOCK_VERSION_RESPONSE = """<ENVELOPE>
    <HEADER><VERSION>1.0</VERSION></HEADER>
    <BODY>
        <DATA>
            <PRODUCTVERSION>TallyPrime Release 4.1</PRODUCTVERSION>
        </DATA>
    </BODY>
</ENVELOPE>"""

MOCK_COMPANIES_RESPONSE = """<ENVELOPE>
    <HEADER><VERSION>1.0</VERSION></HEADER>
    <BODY>
        <DATA>
            <COMPANY><NAME>Sharma Textiles Pvt Ltd</NAME></COMPANY>
            <COMPANY><NAME>Mehta Traders</NAME></COMPANY>
        </DATA>
    </BODY>
</ENVELOPE>"""

MOCK_VOUCHER_SUCCESS_RESPONSE = """<ENVELOPE>
    <HEADER><VERSION>1.0</VERSION></HEADER>
    <BODY>
        <DATA>
            <IMPORTRESULT>
                <CREATED>1</CREATED>
                <ERRORS>0</ERRORS>
            </IMPORTRESULT>
        </DATA>
    </BODY>
</ENVELOPE>"""

class MockTallyHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8')
        
        self.send_response(200)
        self.send_header('Content-type', 'text/xml')
        self.end_headers()

        if "System Information" in post_data:
            self.wfile.write(MOCK_VERSION_RESPONSE.encode('utf-8'))
        elif "List of Companies" in post_data:
            self.wfile.write(MOCK_COMPANIES_RESPONSE.encode('utf-8'))
        elif "Import Data" in post_data:
            self.wfile.write(MOCK_VOUCHER_SUCCESS_RESPONSE.encode('utf-8'))
        else:
            self.wfile.write(MOCK_VERSION_RESPONSE.encode('utf-8'))

    def log_message(self, format, *args):
        pass  # Suppress HTTP server logging during tests

@pytest.fixture(scope="module")
def mock_tally_server():
    server = socketserver.TCPServer(("127.0.0.1", 9999), MockTallyHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.daemon = True
    thread.start()
    yield "http://127.0.0.1:9999"
    server.shutdown()
    server.server_close()

def test_version_check_parsing():
    parsed = TallyXmlTranslator.parse_version_response(MOCK_VERSION_RESPONSE)
    assert parsed["compatible"] is True
    assert "TallyPrime" in parsed["version"]

def test_legacy_erp9_rejection():
    legacy_xml = "<ENVELOPE><BODY><PRODUCTVERSION>Tally.ERP 9 Release 6.6</PRODUCTVERSION></BODY></ENVELOPE>"
    parsed = TallyXmlTranslator.parse_version_response(legacy_xml)
    assert parsed["compatible"] is False
    assert "INCOMPATIBLE VERSION" in parsed["error"]

def test_mock_tally_gateway_integration(mock_tally_server):
    # Setup paired token
    token = PairingManager.generate_local_pairing_token()
    client = TallyGatewayClient(port=9999, pairing_token=token)

    # Test Version Compatibility
    ver_res = client.check_version_compatibility()
    assert ver_res["compatible"] is True

    # Test Companies List
    comp_res = client.get_loaded_companies()
    assert comp_res["status"] == "SUCCESS"
    assert len(comp_res["companies"]) == 2
    assert comp_res["companies"][0]["name"] == "Sharma Textiles Pvt Ltd"

    # Test Voucher Posting with Approval Token
    voucher_res = client.post_voucher(
        firm_id="firm-001",
        client_company_id="client-001",
        company_name="Sharma Textiles Pvt Ltd",
        voucher_type="Purchase",
        date_str="20260401",
        narration="Purchase invoice AI sync",
        idempotency_key="key-uuid-12345",
        ledger_entries=[
            {"ledger_name": "Purchase Account", "amount": 1000.0, "is_debit": True},
            {"ledger_name": "Vendor A", "amount": 1000.0, "is_debit": False}
        ],
        human_approval_token="approval-token-xyz"
    )
    assert voucher_res["success"] is True
    assert voucher_res["created"] == 1

def test_unapproved_posting_prohibited(mock_tally_server):
    token = PairingManager.generate_local_pairing_token()
    client = TallyGatewayClient(port=9999, pairing_token=token)

    with pytest.raises(PermissionError) as exc_info:
        client.post_voucher(
            firm_id="firm-001",
            client_company_id="client-001",
            company_name="Sharma Textiles Pvt Ltd",
            voucher_type="Purchase",
            date_str="20260401",
            narration="Purchase invoice AI sync",
            idempotency_key="key-uuid-12345",
            ledger_entries=[],
            human_approval_token=""  # Empty approval token
        )
    assert "HUMAN APPROVAL REQUIRED" in str(exc_info.value)
