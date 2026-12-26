"""Example usage of source classification models."""

from job_aggregator.domain import (
    CandidateClassification,
    DelegatedSourceReference,
    ExplicitZeroRequestSource,
    HARD_EXCLUSIONS,
    LINKEDIN_EXCLUSION,
    NAUKRI_EXCLUSION,
    OwnedSourceCategory,
    SourceOwnership,
    classify_source_overlap,
    get_hard_exclusion,
    is_hard_exclusion,
)


def main():
    print("=" * 70)
    print("Source Classification and Ownership Models - Example Usage")
    print("=" * 70)
    
    # Example 1: Enabled source with owned category
    print("\n1. Enabled Source (Remote OK):")
    print("-" * 70)
    enabled_source = SourceOwnership(
        source_id="remote-ok",
        classification=CandidateClassification.ENABLED_WITH_VERIFIED_METHOD,
        owned_category=OwnedSourceCategory.GLOBAL_JOB_BOARD,
        owner_specification=None,
    )
    print(f"   Source ID: {enabled_source.source_id}")
    print(f"   Classification: {enabled_source.classification.value}")
    print(f"   Owned Category: {enabled_source.owned_category.value}")
    print(f"   Owner Specification: {enabled_source.owner_specification}")
    
    # Example 2: Delegated source (Canada Job Bank)
    print("\n2. Delegated Source (Canada Job Bank):")
    print("-" * 70)
    delegated_ref = DelegatedSourceReference(
        source_id="canada-job-bank-monthly-open-data",
        display_name="Canada Job Bank monthly open data",
        owner_specification="periodic-opportunity-source-coverage",
        delegation_rationale="Monthly dataset owned by periodic-opportunity-source-coverage",
    )
    print(f"   Source ID: {delegated_ref.source_id}")
    print(f"   Display Name: {delegated_ref.display_name}")
    print(f"   Owner Specification: {delegated_ref.owner_specification}")
    print(f"   Enablement State: {delegated_ref.enablement_state}")
    print(f"   Explicit Zero Request: {delegated_ref.explicit_zero_request}")
    
    # Example 3: Hard exclusions (LinkedIn and Naukri)
    print("\n3. Hard Exclusions:")
    print("-" * 70)
    print(f"   LinkedIn is hard exclusion: {is_hard_exclusion('linkedin')}")
    print(f"   Naukri is hard exclusion: {is_hard_exclusion('naukri')}")
    print(f"   Remote OK is hard exclusion: {is_hard_exclusion('remote-ok')}")
    
    linkedin = get_hard_exclusion("linkedin")
    if linkedin:
        print(f"\n   LinkedIn Exclusion:")
        print(f"     Source ID: {linkedin.source_id}")
        print(f"     Display Name: {linkedin.display_name}")
        print(f"     Classification: {linkedin.classification.value}")
        print(f"     Enablement State: {linkedin.enablement_state}")
        print(f"     Explicit Zero Request: {linkedin.explicit_zero_request}")
    
    # Example 4: Classification overlap logic
    print("\n4. Classification Overlap Precedence:")
    print("-" * 70)
    
    # Company career portal
    is_owned, delegation = classify_source_overlap(is_company_career_portal=True)
    print(f"   Company career portal:")
    print(f"     Locally owned: {is_owned}")
    print(f"     Delegation target: {delegation}")
    
    # Monthly dataset
    is_owned, delegation = classify_source_overlap(is_monthly_dataset=True)
    print(f"\n   Monthly dataset:")
    print(f"     Locally owned: {is_owned}")
    print(f"     Delegation target: {delegation}")
    
    # Freelance with discrete API
    is_owned, delegation = classify_source_overlap(is_freelance_with_discrete_api=True)
    print(f"\n   Freelance with discrete API:")
    print(f"     Locally owned: {is_owned}")
    print(f"     Delegation target: {delegation}")
    
    # Precedence: Company portal over monthly dataset
    is_owned, delegation = classify_source_overlap(
        is_company_career_portal=True,
        is_monthly_dataset=True,
    )
    print(f"\n   Company portal + Monthly dataset (precedence test):")
    print(f"     Locally owned: {is_owned}")
    print(f"     Delegation target: {delegation}")
    print(f"     → Company portal takes precedence")
    
    # Example 5: All classifications
    print("\n5. All Candidate Classifications:")
    print("-" * 70)
    for classification in CandidateClassification:
        print(f"   - {classification.value}")
    
    # Example 6: All owned categories
    print("\n6. All Owned Source Categories:")
    print("-" * 70)
    for category in OwnedSourceCategory:
        print(f"   - {category.value}")
    
    # Example 7: Hard exclusions registry
    print("\n7. Hard Exclusions Registry:")
    print("-" * 70)
    print(f"   Total hard exclusions: {len(HARD_EXCLUSIONS)}")
    for source_id, exclusion in HARD_EXCLUSIONS.items():
        print(f"   - {source_id}: {exclusion.display_name}")
    
    print("\n" + "=" * 70)
    print("Example completed successfully!")
    print("=" * 70)


if __name__ == "__main__":
    main()
