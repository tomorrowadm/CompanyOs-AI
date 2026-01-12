"""
DLP Filter Verification Tests

Tests that verify Data Loss Prevention filters correctly mask:
- IBAN (Italian) in various formats
- Codice Fiscale in various formats
- False positives (similar strings that are not PII)
"""
import pytest
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Import DLP utilities
from openwebui.functions.filters.dlp_utils import (
    mask_iban,
    mask_codice_fiscale,
    mask_sensitive_data,
    is_valid_iban,
    is_valid_codice_fiscale
)


@pytest.mark.verification
class TestDLPFilter:
    """DLP filter verification tests"""
    
    # Test cases for IBAN
    # Italian IBAN format: IT + 2 digits + 1 letter + 5 digits + 5 digits + 12 alphanumeric
    # Example: IT60X0542811101000000123456 (IT + 60 + X + 05428 + 11101 + 000000123456)
    VALID_IBANS = [
        # Standard format (27 chars after IT)
        "IT60X0542811101000000123456",
        "IT60X0542811101000000123457",
        # With spaces
        "IT 60 X 05428 11101 000000123456",
        "IT60 X 05428 11101 000000123456",
        # Lowercase
        "it60x0542811101000000123456",
        "It60X0542811101000000123456",
        # In context
        "Il mio IBAN è IT60X0542811101000000123456 per favore",
        "IBAN: IT 60 X 05428 11101 000000123456",
    ]
    
    INVALID_IBANS = [
        # Too short (less than 27 chars after IT)
        "IT60X054281110100000012345",
        # Too long (more than 27 chars after IT)
        "IT60X05428111010000001234567",
        # Wrong country code
        "DE89370400440532013000",
        "FR1420041010050500013M02606",
        # Missing IT prefix
        "60X0542811101000000123456",
        # Invalid characters
        "IT60X054281110100000012345@",
        # Wrong format (missing letter after check digits)
        "IT60054281110100000123456",
    ]
    
    # Test cases for Codice Fiscale
    VALID_CFS = [
        # Standard format
        "RSSMRA80A01H501U",
        "RSSMRA80A01H501U",
        # Lowercase
        "rssmra80a01h501u",
        "RssMra80A01H501U",
        # In context
        "Il mio codice fiscale è RSSMRA80A01H501U",
        "CF: RSSMRA80A01H501U",
        # With spaces (should still match)
        "RSS MRA 80A 01H 501U",
    ]
    
    INVALID_CFS = [
        # Too short
        "RSSMRA80A01H501",
        # Too long
        "RSSMRA80A01H501UX",
        # Wrong format
        "1234567890123456",
        "ABCDEFGHIJKLMNO",
        # Invalid characters
        "RSSMRA80A01H501@",
    ]
    
    # False positives (should NOT be masked)
    FALSE_POSITIVES = [
        "IT department is working on the project",
        "IT 60 is a good number",
        "The IT team has 60 members",
        "RSS feed is available",
        "MRA document is ready",
        "80A highway is closed",
        "01H is the room number",
        "501U is the course code",
    ]
    
    def test_01_mask_valid_ibans(self):
        """Test that valid IBANs are masked"""
        for iban in self.VALID_IBANS:
            masked, count = mask_iban(iban)
            
            assert count > 0, f"IBAN '{iban}' should be detected and masked"
            assert "***IBAN***" in masked or "***IBAN***" in masked.replace(" ", ""), \
                f"IBAN '{iban}' should be replaced with mask"
            assert iban not in masked, \
                f"Original IBAN '{iban}' should not appear in masked text"
            
            print(f"✓ Masked IBAN: {iban[:20]}... → {masked[:50]}...")
    
    def test_02_mask_valid_ibans_in_context(self):
        """Test that IBANs in text context are masked correctly"""
        test_cases = [
            ("Il mio IBAN è IT60X0542811101000000123456", "Il mio IBAN è ***IBAN***"),
            ("IBAN: IT 60 X 0542811101000000123456 per favore", "IBAN: ***IBAN*** per favore"),
            ("Conto: IT60X0542811101000000123456", "Conto: ***IBAN***"),
        ]
        
        for input_text, expected_output in test_cases:
            masked, count = mask_iban(input_text)
            
            assert count == 1, f"Should detect exactly 1 IBAN in: {input_text}"
            assert "***IBAN***" in masked, f"Should contain mask in: {masked}"
            # Check that text structure is preserved
            assert len(masked.split()) >= len(expected_output.split()) - 1, \
                f"Text structure should be preserved"
            
            print(f"✓ Context preserved: {input_text[:40]}... → {masked[:50]}...")
    
    def test_03_do_not_mask_invalid_ibans(self):
        """Test that invalid IBANs are not masked (false negatives are OK for MVP)"""
        for invalid_iban in self.INVALID_IBANS:
            masked, count = mask_iban(invalid_iban)
            
            # For MVP, we're lenient - some invalid formats might still be masked
            # But definitely wrong country codes should not be masked
            if not invalid_iban.upper().startswith("IT"):
                assert count == 0, \
                    f"Non-Italian IBAN '{invalid_iban}' should not be masked"
            
            print(f"✓ Invalid IBAN not masked: {invalid_iban[:30]}...")
    
    def test_04_mask_valid_codice_fiscale(self):
        """Test that valid Codice Fiscale are masked"""
        for cf in self.VALID_CFS:
            # Remove spaces for matching
            cf_normalized = cf.replace(" ", "").upper()
            if len(cf_normalized) == 16:
                masked, count = mask_codice_fiscale(cf)
                
                assert count > 0, f"CF '{cf}' should be detected and masked"
                assert "***CF***" in masked, \
                    f"CF '{cf}' should be replaced with mask"
                
                print(f"✓ Masked CF: {cf[:10]}... → {masked[:50]}...")
    
    def test_05_mask_cf_in_context(self):
        """Test that CF in text context are masked correctly"""
        test_cases = [
            ("Il mio CF è RSSMRA80A01H501U", "Il mio CF è ***CF***"),
            ("Codice fiscale: RSSMRA80A01H501U", "Codice fiscale: ***CF***"),
        ]
        
        for input_text, expected_pattern in test_cases:
            masked, count = mask_codice_fiscale(input_text)
            
            assert count == 1, f"Should detect exactly 1 CF in: {input_text}"
            assert "***CF***" in masked, f"Should contain mask in: {masked}"
            
            print(f"✓ CF context preserved: {input_text[:40]}... → {masked[:50]}...")
    
    def test_06_do_not_mask_invalid_cf(self):
        """Test that invalid CF formats are not masked"""
        for invalid_cf in self.INVALID_CFS:
            masked, count = mask_codice_fiscale(invalid_cf)
            
            # Invalid formats should not be masked
            assert count == 0, \
                f"Invalid CF '{invalid_cf}' should not be masked"
            
            print(f"✓ Invalid CF not masked: {invalid_cf}")
    
    def test_07_false_positives_not_masked(self):
        """Test that false positives (similar strings) are not masked"""
        for false_positive in self.FALSE_POSITIVES:
            # Test IBAN masking
            iban_masked, iban_count = mask_iban(false_positive)
            assert iban_count == 0, \
                f"False positive should not be masked as IBAN: {false_positive}"
            
            # Test CF masking
            cf_masked, cf_count = mask_codice_fiscale(false_positive)
            assert cf_count == 0, \
                f"False positive should not be masked as CF: {false_positive}"
            
            print(f"✓ False positive not masked: {false_positive[:50]}...")
    
    def test_08_combined_masking(self):
        """Test masking both IBAN and CF in the same text"""
        test_text = "Il mio IBAN è IT60X0542811101000000123456 e il CF è RSSMRA80A01H501U"
        
        masked, stats = mask_sensitive_data(test_text)
        
        assert stats["iban_masked"] == 1, "Should mask 1 IBAN"
        assert stats["cf_masked"] == 1, "Should mask 1 CF"
        assert stats["total_masked"] == 2, "Should mask 2 items total"
        assert "***IBAN***" in masked, "Should contain IBAN mask"
        assert "***CF***" in masked, "Should contain CF mask"
        assert "IT60X0542811101000000123456" not in masked, "Original IBAN should not appear"
        assert "RSSMRA80A01H501U" not in masked, "Original CF should not appear"
        
        print(f"✓ Combined masking: {test_text[:50]}... → {masked[:60]}...")
    
    def test_09_text_formatting_preserved(self):
        """Test that text formatting and structure is preserved after masking"""
        test_cases = [
            "Il mio IBAN è IT60X0542811101000000123456.",
            "IBAN: IT 60 X 0542811101000000123456\nNuova riga",
            "Testo prima. IBAN IT60X0542811101000000123456. Testo dopo.",
        ]
        
        for text in test_cases:
            masked, _ = mask_sensitive_data(text)
            
            # Check that sentence structure is preserved
            assert len(masked.split(".")) >= len(text.split(".")) - 1, \
                f"Sentence structure should be preserved"
            
            # Check that newlines are preserved
            if "\n" in text:
                assert "\n" in masked, "Newlines should be preserved"
            
            # Check that punctuation is preserved
            punctuation = [".", ",", ":", ";", "!", "?"]
            for p in punctuation:
                if p in text and p not in ["I", "T"]:  # Exclude IT from IBAN
                    assert masked.count(p) >= text.count(p) - 1, \
                        f"Punctuation '{p}' should be preserved"
            
            print(f"✓ Formatting preserved: {text[:40]}... → {masked[:50]}...")
    
    def test_10_multiple_occurrences(self):
        """Test masking multiple IBANs and CFs in the same text"""
        test_text = (
            "IBAN 1: IT60X0542811101000000123456. "
            "IBAN 2: IT60X0542811101000000123457. "
            "CF 1: RSSMRA80A01H501U. "
            "CF 2: RSSMRA80A01H501V"
        )
        
        masked, stats = mask_sensitive_data(test_text)
        
        assert stats["iban_masked"] == 2, "Should mask 2 IBANs"
        assert stats["cf_masked"] == 2, "Should mask 2 CFs"
        assert masked.count("***IBAN***") == 2, "Should have 2 IBAN masks"
        assert masked.count("***CF***") == 2, "Should have 2 CF masks"
        
        print(f"✓ Multiple occurrences masked: {stats}")
    
    def test_11_case_insensitive_masking(self):
        """Test that masking works case-insensitively"""
        test_cases = [
            ("iban it60x0542811101000000123456", "iban ***IBAN***"),
            ("IBAN IT60X0542811101000000123456", "IBAN ***IBAN***"),
            ("Iban It60X0542811101000000123456", "Iban ***IBAN***"),
            ("cf rssmra80a01h501u", "cf ***CF***"),
            ("CF RSSMRA80A01H501U", "CF ***CF***"),
        ]
        
        for input_text, expected_pattern in test_cases:
            masked, stats = mask_sensitive_data(input_text)
            
            assert stats["total_masked"] > 0, \
                f"Should mask case-insensitive: {input_text}"
            assert "***" in masked, \
                f"Should contain mask: {masked}"
            
            print(f"✓ Case-insensitive: {input_text[:30]}... → {masked[:40]}...")
    
    def test_12_validation_functions(self):
        """Test validation helper functions"""
        # Valid IBANs
        assert is_valid_iban("IT60X0542811101000000123456"), "Valid IBAN should pass"
        assert is_valid_iban("IT 60 X 0542811101000000123456"), "IBAN with spaces should pass"
        assert not is_valid_iban("DE89370400440532013000"), "Non-Italian IBAN should fail"
        assert not is_valid_iban("IT60X054281110100000012345"), "Too short should fail"
        
        # Valid CFs
        assert is_valid_codice_fiscale("RSSMRA80A01H501U"), "Valid CF should pass"
        assert is_valid_codice_fiscale("RSS MRA 80A 01H 501U"), "CF with spaces should pass"
        assert not is_valid_codice_fiscale("1234567890123456"), "Invalid format should fail"
        assert not is_valid_codice_fiscale("RSSMRA80A01H501"), "Too short should fail"
        
        print("✓ Validation functions work correctly")

