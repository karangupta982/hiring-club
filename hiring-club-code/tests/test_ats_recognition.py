"""Tests for ATS recognition and company identity.

Tests Task 2.1-2.2: ATS fingerprints and company identity.
Requirements: 2.1-2.6, 3.3, 4.4
"""

import pytest

from job_aggregator.domain.company_coverage import ATSFamily
from job_aggregator.services.ats_recognition import (
    ATSRecognitionEngine,
    CompanyIdentity,
    CompanyIdentityVerifier,
)


class TestATSRecognition:
    """Test ATS family recognition."""
    
    def test_recognize_greenhouse(self):
        """Greenhouse domain recognized."""
        engine = ATSRecognitionEngine()
        result = engine.recognize("https://boards.greenhouse.io/company/jobs")
        
        assert result.recognized
        assert result.family == ATSFamily.GREENHOUSE
        assert result.confidence == "high"
    
    def test_recognize_lever(self):
        """Lever domain recognized."""
        engine = ATSRecognitionEngine()
        result = engine.recognize("https://jobs.lever.co/company")
        
        assert result.recognized
        assert result.family == ATSFamily.LEVER
        assert result.confidence == "high"
    
    def test_recognize_workable(self):
        """Workable domain recognized."""
        engine = ATSRecognitionEngine()
        result = engine.recognize("https://apply.workable.com/company/")
        
        assert result.recognized
        assert result.family == ATSFamily.WORKABLE
        assert result.confidence == "high"
    
    def test_unrecognized_url(self):
        """Unrecognized URL returns unresolved."""
        engine = ATSRecognitionEngine()
        result = engine.recognize("https://unknown-ats.com/jobs")
        
        assert not result.recognized
        assert result.family is None
    
    def test_empty_url(self):
        """Empty URL handled gracefully."""
        engine = ATSRecognitionEngine()
        result = engine.recognize("")
        
        assert not result.recognized
        assert "No URL provided" in result.evidence
    
    def test_multiple_ats_patterns_scores_highest(self):
        """URL matching multiple patterns picks highest score."""
        engine = ATSRecognitionEngine()
        # Workday URL
        result = engine.recognize("https://company.myworkdayjobs.com/careers")
        
        assert result.recognized
        assert result.family == ATSFamily.WORKDAY
    
    def test_complete_family_counts_includes_zeros(self):
        """Family counts include all families with zeros."""
        engine = ATSRecognitionEngine()
        
        recognized = [ATSFamily.GREENHOUSE, ATSFamily.GREENHOUSE, ATSFamily.LEVER]
        counts = engine.get_complete_family_counts(recognized)
        
        # Should have all named families
        assert ATSFamily.GREENHOUSE in counts
        assert counts[ATSFamily.GREENHOUSE] == 2
        assert ATSFamily.LEVER in counts
        assert counts[ATSFamily.LEVER] == 1
        
        # Should have zeros for unrecognized
        assert ATSFamily.WORKABLE in counts
        assert counts[ATSFamily.WORKABLE] == 0


class TestCompanyIdentity:
    """Test company identity normalization."""
    
    def test_normalize_name_lowercase(self):
        """Names normalized to lowercase."""
        normalized = CompanyIdentity.normalize_name("Company Name")
        assert normalized == "company name"
    
    def test_normalize_name_strips_inc(self):
        """Inc suffix removed."""
        normalized = CompanyIdentity.normalize_name("Company Inc")
        assert normalized == "company"
    
    def test_normalize_name_strips_llc(self):
        """LLC suffix removed."""
        normalized = CompanyIdentity.normalize_name("Company LLC")
        assert normalized == "company"
    
    def test_normalize_name_keeps_inc_if_whole_name(self):
        """Inc kept if it's the whole name (edge case)."""
        normalized = CompanyIdentity.normalize_name("Inc")
        assert normalized == "inc"
    
    def test_extract_domain_from_url(self):
        """Domain extracted from URL."""
        domain = CompanyIdentity.extract_domain("https://www.example.com/careers")
        assert domain == "example.com"
    
    def test_extract_domain_removes_www(self):
        """www prefix removed from domain."""
        domain = CompanyIdentity.extract_domain("https://www.example.com")
        assert domain == "example.com"
    
    def test_extract_domain_invalid_url(self):
        """Invalid URL returns None."""
        domain = CompanyIdentity.extract_domain("not-a-url")
        assert domain is None


class TestCompanyIdentityVerifier:
    """Test company identity verification."""
    
    def test_strong_match_on_domain(self):
        """Domain match provides strong evidence."""
        verifier = CompanyIdentityVerifier()
        
        company = CompanyIdentity(
            raw_name="Acme Corp",
            normalized_name="acme corp",
            registered_domains=("acme.com", "acmecorp.com"),
        )
        
        evidence = {
            "domain": "acme.com",
            "organization_name": "ACME Corporation",
        }
        
        result = verifier.verify_match(company, evidence)
        
        assert result.decision == "match"
        assert result.confidence == "strong"
        assert "domain_match" in result.evidence
    
    def test_weak_match_on_name_only(self):
        """Name-only match is weak."""
        verifier = CompanyIdentityVerifier()
        
        company = CompanyIdentity(
            raw_name="Acme Corp",
            normalized_name="acme corp",
        )
        
        evidence = {
            "organization_name": "Acme Corp",
        }
        
        result = verifier.verify_match(company, evidence)
        
        assert result.decision == "match"
        assert result.confidence == "weak"
    
    def test_mismatch_on_different_domain(self):
        """Different domain is strong mismatch."""
        verifier = CompanyIdentityVerifier()
        
        company = CompanyIdentity(
            raw_name="Acme Corp",
            normalized_name="acme corp",
            registered_domains=("acme.com",),
        )
        
        evidence = {
            "domain": "other-company.com",
        }
        
        result = verifier.verify_match(company, evidence)
        
        assert result.decision == "mismatch"
        assert result.confidence == "strong"
        assert result.conflicting_evidence is not None
    
    def test_insufficient_evidence(self):
        """No strong evidence returns insufficient."""
        verifier = CompanyIdentityVerifier()
        
        company = CompanyIdentity(
            raw_name="Acme Corp",
            normalized_name="acme corp",
        )
        
        evidence = {}  # No evidence
        
        result = verifier.verify_match(company, evidence)
        
        assert result.decision == "insufficient"
        assert result.confidence == "insufficient"
