import xml.etree.ElementTree as ET
from typing import Dict, Any, List, Optional
import uuid

class TallyXmlTranslator:
    """
    Isolated XML translation layer for Tally Prime (Release 4.0+).
    Encapsulates all XML ENVELOPE / HEADER / BODY / TALLYMESSAGE structures.
    """

    @staticmethod
    def build_version_check_request() -> str:
        """Build XML request to query Tally version details."""
        envelope = ET.Element("ENVELOPE")
        header = ET.SubElement(envelope, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Export Data"
        body = ET.SubElement(envelope, "BODY")
        export_data = ET.SubElement(body, "EXPORTDATA")
        req_desc = ET.SubElement(export_data, "REQUESTDESC")
        ET.SubElement(req_desc, "REPORTNAME").text = "System Information"
        return ET.tostring(envelope, encoding="utf-8").decode("utf-8")

    @staticmethod
    def parse_version_response(xml_str: str) -> Dict[str, Any]:
        """
        Parses system information response.
        Ensures Tally Prime Release 4.0+ target compliance.
        """
        try:
            root = ET.fromstring(xml_str)
            prod_elem = root.find(".//PRODUCTVERSION")
            ver_elem = root.find(".//VERSION")
            
            version = "Unknown"
            if prod_elem is not None and prod_elem.text:
                version = prod_elem.text
            elif ver_elem is not None and ver_elem.text:
                version = ver_elem.text
            
            # Check if version indicates Tally.ERP 9 or older version
            if "ERP 9" in version.upper() or "ERP9" in version.upper():
                return {
                    "compatible": False,
                    "version": version,
                    "error": "INCOMPATIBLE VERSION: Tally.ERP 9 detected. Only TallyPrime Release 4.0+ is supported."
                }
            
            return {
                "compatible": True,
                "version": version,
                "error": None
            }
        except ET.ParseError:
            return {"compatible": False, "version": "Unknown", "error": "Invalid XML response from Tally."}


    @staticmethod
    def build_company_list_request() -> str:
        """Build XML request to list open/loaded companies in Tally."""
        envelope = ET.Element("ENVELOPE")
        header = ET.SubElement(envelope, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Export Data"
        body = ET.SubElement(envelope, "BODY")
        export_data = ET.SubElement(body, "EXPORTDATA")
        req_desc = ET.SubElement(export_data, "REQUESTDESC")
        ET.SubElement(req_desc, "REPORTNAME").text = "List of Companies"
        return ET.tostring(envelope, encoding="utf-8").decode("utf-8")

    @staticmethod
    def parse_company_list_response(xml_str: str) -> List[Dict[str, str]]:
        """Parses loaded company response XML."""
        companies = []
        try:
            root = ET.fromstring(xml_str)
            for comp_node in root.findall(".//COMPANY"):
                name = comp_node.findtext("NAME") or comp_node.text
                if name:
                    companies.append({"name": name.strip()})
        except ET.ParseError:
            pass
        return companies

    @staticmethod
    def build_fetch_ledgers_request(company_name: str) -> str:
        """Build XML request to fetch ledgers for a specific company."""
        envelope = ET.Element("ENVELOPE")
        header = ET.SubElement(envelope, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Export Data"
        body = ET.SubElement(envelope, "BODY")
        export_data = ET.SubElement(body, "EXPORTDATA")
        req_desc = ET.SubElement(export_data, "REQUESTDESC")
        ET.SubElement(req_desc, "REPORTNAME").text = "List of Ledgers"
        
        static_variables = ET.SubElement(req_desc, "STATICVARIABLES")
        ET.SubElement(static_variables, "SVCURRENTCOMPANY").text = company_name
        return ET.tostring(envelope, encoding="utf-8").decode("utf-8")

    @staticmethod
    def parse_ledgers_response(xml_str: str) -> List[Dict[str, Any]]:
        """Parses ledgers XML response."""
        ledgers = []
        try:
            root = ET.fromstring(xml_str)
            for msg in root.findall(".//TALLYMESSAGE"):
                ledger_node = msg.find("LEDGER")
                if ledger_node is not None:
                    name = ledger_node.get("NAME") or ledger_node.findtext("NAME")
                    parent = ledger_node.findtext("PARENT")
                    if name:
                        ledgers.append({"name": name, "parent": parent})
        except ET.ParseError:
            pass
        return ledgers

    @staticmethod
    def build_post_voucher_request(
        company_name: str,
        voucher_type: str,  # Purchase, Payment, Journal
        date_str: str,       # YYYYMMDD
        narration: str,
        idempotency_key: str,
        ledger_entries: List[Dict[str, Any]]
    ) -> str:
        """
        Builds XML payload for importing a new Voucher into Tally Prime.
        Embeds client-generated idempotency key in REMOTEID / GUID.
        """
        envelope = ET.Element("ENVELOPE")
        header = ET.SubElement(envelope, "HEADER")
        ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
        
        body = ET.SubElement(envelope, "BODY")
        import_data = ET.SubElement(body, "IMPORTDATA")
        
        request_desc = ET.SubElement(import_data, "REQUESTDESC")
        ET.SubElement(request_desc, "REPORTNAME").text = "All Masters"
        
        static_variables = ET.SubElement(request_desc, "STATICVARIABLES")
        ET.SubElement(static_variables, "SVCURRENTCOMPANY").text = company_name

        request_data = ET.SubElement(import_data, "REQUESTDATA")
        tally_message = ET.SubElement(request_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
        
        voucher = ET.SubElement(tally_message, "VOUCHER", {
            "VCHTYPE": voucher_type,
            "ACTION": "Create",
            "OBJVIEW": "Accounting Voucher"
        })
        
        # Idempotency Remote ID / GUID tracking
        ET.SubElement(voucher, "GUID").text = idempotency_key
        ET.SubElement(voucher, "REMOTEID").text = f"CA-PLATFORM-{idempotency_key}"
        ET.SubElement(voucher, "VOUCHERTYPENAME").text = voucher_type
        ET.SubElement(voucher, "DATE").text = date_str
        ET.SubElement(voucher, "NARRATION").text = narration

        # Ledger Entries
        for entry in ledger_entries:
            all_ledger = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
            ET.SubElement(all_ledger, "LEDGERNAME").text = entry["ledger_name"]
            ET.SubElement(all_ledger, "ISDEEMEDPOSITIVE").text = "YES" if entry.get("is_debit", True) else "NO"
            amount = entry["amount"]
            # Tally convention: Debit is negative, Credit is positive
            tally_amount = -abs(amount) if entry.get("is_debit", True) else abs(amount)
            ET.SubElement(all_ledger, "AMOUNT").text = f"{tally_amount:.2f}"

        return ET.tostring(envelope, encoding="utf-8").decode("utf-8")

    @staticmethod
    def parse_post_voucher_response(xml_str: str) -> Dict[str, Any]:
        """Parses voucher import response XML."""
        try:
            root = ET.fromstring(xml_str)
            created = root.findtext(".//CREATED")
            errors = root.findtext(".//LINEERROR") or root.findtext(".//ERRORS")
            
            if created and int(created) > 0:
                return {"success": True, "created": int(created), "error": None}
            return {"success": False, "created": 0, "error": errors or "Failed to create voucher in Tally."}
        except ET.ParseError:
            return {"success": False, "created": 0, "error": "Invalid XML response."}
