"""
DLP (Data Loss Prevention) Utilities

Pure functions for masking sensitive data like IBAN and Codice Fiscale.
These functions are reusable and can be tested independently.
"""
import re
from typing import List, Tuple


# IBAN regex patterns
# Italian IBAN: IT + 2 check digits + 1 letter (CIN) + 5 digits (ABI) + 5 digits (CAB) + 12 alphanumeric
# Format: ITkk X AAAAA BBBBB CCCCCCCCCCCC (total 27 chars after IT)
# Simplified: IT + 2 digits + 1 letter + 23 alphanumeric characters
IBAN_IT_PATTERN = r"\bIT\d{2}[A-Z]\d{5}\d{5}[A-Z0-9]{12}\b"
IBAN_IT_PATTERN_FLEXIBLE = r"\bIT\s?\d{2}\s?[A-Z]\s?\d{5}\s?\d{5}\s?[A-Z0-9]{12}\b"

# Codice Fiscale (Italian tax code) regex
# Format: 6 letters + 2 digits + 1 letter + 2 digits + 1 letter + 3 digits + 1 letter
# Example: RSSMRA80A01H501U or RSS MRA 80A 01H 501U
# Standard pattern (no spaces): 6 letters + 2 digits + 1 letter + 2 digits + 1 letter + 3 digits + 1 letter
CF_PATTERN = r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b"
# Flexible pattern (with optional spaces anywhere): allows spaces between any groups
CF_PATTERN_FLEXIBLE = r"\b[A-Z]{3}\s+[A-Z]{3}\s+\d{2}[A-Z]\s+\d{2}[A-Z]\s+\d{3}[A-Z]\b|" \
                      r"\b[A-Z]{6}\s+\d{2}\s+[A-Z]\s+\d{2}\s+[A-Z]\s+\d{3}\s+[A-Z]\b|" \
                      r"\b[A-Z]{6}\s?\d{2}\s?[A-Z]\s?\d{2}\s?[A-Z]\s?\d{3}\s?[A-Z]\b"


def mask_iban(text: str, mask: str = "***IBAN***") -> Tuple[str, int]:
    """
    Mask Italian IBAN in text.
    
    Args:
        text: Input text containing potential IBANs
        mask: Replacement string for masked IBANs
        
    Returns:
        Tuple of (masked_text, count_of_masked_ibans)
    """
    masked_text = text
    count = 0
    
    # First try flexible pattern (with spaces) to catch more variations
    pattern_flexible = re.compile(IBAN_IT_PATTERN_FLEXIBLE, re.IGNORECASE)
    matches = list(pattern_flexible.finditer(text))
    
    if matches:
        # Collect all matches with their positions
        replacements = []
        for match in matches:
            replacements.append((match.start(), match.end(), match.group()))
        
        # Apply replacements in reverse order to preserve positions
        for start, end, original in reversed(replacements):
            masked_text = masked_text[:start] + mask + masked_text[end:]
            count += 1
    else:
        # Try standard pattern (no spaces)
        pattern_standard = re.compile(IBAN_IT_PATTERN, re.IGNORECASE)
        matches = list(pattern_standard.finditer(text))
        
        replacements = []
        for match in matches:
            replacements.append((match.start(), match.end(), match.group()))
        
        for start, end, original in reversed(replacements):
            masked_text = masked_text[:start] + mask + masked_text[end:]
            count += 1
    
    return masked_text, count


def mask_codice_fiscale(text: str, mask: str = "***CF***") -> Tuple[str, int]:
    """
    Mask Italian Codice Fiscale in text.
    
    Args:
        text: Input text containing potential CFs
        mask: Replacement string for masked CFs
        
    Returns:
        Tuple of (masked_text, count_of_masked_cfs)
    """
    masked_text = text
    count = 0
    
    # Try multiple patterns to catch different formats
    patterns = [
        # Pattern 1: Standard (no spaces): RSSMRA80A01H501U
        (CF_PATTERN, False),
        # Pattern 2: With spaces between 3-letter groups: RSS MRA 80A 01H 501U
        (r"\b[A-Z]{3}\s+[A-Z]{3}\s+\d{2}[A-Z]\s+\d{2}[A-Z]\s+\d{3}[A-Z]\b", True),
        # Pattern 3: With optional spaces anywhere: RSSMRA 80 A 01 H 501 U
        (r"\b[A-Z]{6}\s+\d{2}\s+[A-Z]\s+\d{2}\s+[A-Z]\s+\d{3}\s+[A-Z]\b", True),
        # Pattern 4: Minimal spaces: RSSMRA80 A01H501U
        (r"\b[A-Z]{6}\s?\d{2}\s?[A-Z]\s?\d{2}\s?[A-Z]\s?\d{3}\s?[A-Z]\b", True),
    ]
    
    all_replacements = []
    
    for pattern_str, allow_spaces in patterns:
        pattern = re.compile(pattern_str, re.IGNORECASE)
        matches = list(pattern.finditer(masked_text))
        
        for match in matches:
            matched_text = match.group()
            # Validation: CF should be exactly 16 characters (excluding spaces)
            normalized = matched_text.replace(" ", "").replace("\t", "")
            if len(normalized) == 16 and normalized.isalnum():
                # Check if this match overlaps with already collected replacements
                overlap = False
                for start, end, _ in all_replacements:
                    if not (match.end() <= start or match.start() >= end):
                        overlap = True
                        break
                if not overlap:
                    all_replacements.append((match.start(), match.end(), matched_text))
    
    # Apply replacements in reverse order to preserve positions
    for start, end, original in reversed(all_replacements):
        masked_text = masked_text[:start] + mask + masked_text[end:]
        count += 1
    
    return masked_text, count


def mask_sensitive_data(text: str, iban_mask: str = "***IBAN***", cf_mask: str = "***CF***") -> Tuple[str, dict]:
    """
    Mask all sensitive data (IBAN and CF) in text.
    
    Args:
        text: Input text
        iban_mask: Replacement string for IBANs
        cf_mask: Replacement string for CFs
        
    Returns:
        Tuple of (masked_text, stats_dict) where stats contains counts
    """
    # Mask IBAN first
    masked_text, iban_count = mask_iban(text, iban_mask)
    
    # Then mask CF (on already masked text to avoid double masking)
    masked_text, cf_count = mask_codice_fiscale(masked_text, cf_mask)
    
    stats = {
        "iban_masked": iban_count,
        "cf_masked": cf_count,
        "total_masked": iban_count + cf_count
    }
    
    return masked_text, stats


def is_valid_iban(iban: str) -> bool:
    """
    Check if a string is a valid Italian IBAN format.
    
    Args:
        iban: String to check
        
    Returns:
        True if valid IBAN format, False otherwise
    """
    # Remove spaces and convert to uppercase
    normalized = re.sub(r"\s+", "", iban.upper())
    
    # Check format: IT + 2 digits + 1 letter + 5 digits + 5 digits + 12 alphanumeric
    # Total: 27 characters after IT
    pattern = re.compile(r"^IT\d{2}[A-Z]\d{5}\d{5}[A-Z0-9]{12}$")
    return bool(pattern.match(normalized))


def is_valid_codice_fiscale(cf: str) -> bool:
    """
    Check if a string is a valid Codice Fiscale format.
    
    Args:
        cf: String to check
        
    Returns:
        True if valid CF format, False otherwise
    """
    # Remove spaces and convert to uppercase
    normalized = re.sub(r"\s+", "", cf.upper())
    
    # Check format: 6 letters + 2 digits + 1 letter + 2 digits + 1 letter + 3 digits + 1 letter
    pattern = re.compile(r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$")
    return bool(pattern.match(normalized))

