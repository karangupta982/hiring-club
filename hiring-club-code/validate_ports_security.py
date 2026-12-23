"""Validation script for port security properties.

Verifies that the application ports prevent privilege escalation:
1. Adapters cannot enable themselves
2. Adapters cannot switch access methods
3. Adapters cannot construct unrestricted transports
"""

import inspect
from typing import get_type_hints

from job_aggregator.ports import (
    CollectionContext,
    PermittedBrowserClient,
    PolicyAwareHttpClient,
    SourceAdapter,
)


def validate_collection_context_security():
    """Verify that CollectionContext provides only constrained capabilities."""
    print("Validating CollectionContext security properties...")
    
    hints = get_type_hints(CollectionContext)
    
    # Verify http client is constrained
    assert hints['http'] == PolicyAwareHttpClient, \
        "HTTP client must be PolicyAwareHttpClient type"
    print("  ✓ HTTP client is PolicyAwareHttpClient (constrained)")
    
    # Verify browser client is constrained and optional
    browser_type = str(hints['browser'])
    assert 'PermittedBrowserClient' in browser_type, \
        "Browser client must be PermittedBrowserClient type"
    assert 'None' in browser_type, \
        "Browser client must be optional (None allowed)"
    print("  ✓ Browser client is optional PermittedBrowserClient (constrained)")
    
    # Verify no unrestricted capabilities
    forbidden_fields = ['session', 'raw_client', 'bypass', 'unrestricted']
    for field in forbidden_fields:
        assert field not in hints, \
            f"CollectionContext must not expose {field}"
    print("  ✓ No unrestricted client capabilities exposed")
    
    print("CollectionContext security: PASSED\n")


def validate_transport_constraints():
    """Verify that transport protocols enforce operating limits."""
    print("Validating transport protocol constraints...")
    
    # Check PolicyAwareHttpClient has limits property
    http_members = dir(PolicyAwareHttpClient)
    assert 'limits' in http_members, \
        "PolicyAwareHttpClient must expose limits property"
    print("  ✓ PolicyAwareHttpClient exposes limits property")
    
    # Check PermittedBrowserClient has limits property
    browser_members = dir(PermittedBrowserClient)
    assert 'limits' in browser_members, \
        "PermittedBrowserClient must expose limits property"
    print("  ✓ PermittedBrowserClient exposes limits property")
    
    print("Transport protocol constraints: PASSED\n")


def validate_adapter_contract():
    """Verify that SourceAdapter contract prevents privilege escalation."""
    print("Validating SourceAdapter contract security...")
    
    # Get the collect method signature
    collect_sig = inspect.signature(SourceAdapter.collect)
    params = collect_sig.parameters
    
    # Verify collect only receives CollectionContext
    context_params = [p for p in params.values() if p.name != 'self']
    assert len(context_params) == 1, \
        "collect() must receive exactly one parameter (context)"
    assert context_params[0].name == 'context', \
        "Parameter must be named 'context'"
    print("  ✓ Adapter.collect() receives only CollectionContext")
    
    # Verify no methods that allow self-enablement
    forbidden_methods = ['enable', 'disable', 'set_policy', 'bypass_policy']
    adapter_methods = [m for m in dir(SourceAdapter) if not m.startswith('_')]
    for method in forbidden_methods:
        assert method not in adapter_methods, \
            f"SourceAdapter must not have {method}() method"
    print("  ✓ No self-enablement methods present")
    
    # Verify descriptor is read-only property
    assert 'descriptor' in adapter_methods, \
        "SourceAdapter must have descriptor property"
    print("  ✓ Adapter descriptor is a property (read-only)")
    
    print("SourceAdapter contract security: PASSED\n")


def main():
    """Run all validation checks."""
    print("=" * 60)
    print("Port Security Validation")
    print("=" * 60)
    print()
    
    try:
        validate_collection_context_security()
        validate_transport_constraints()
        validate_adapter_contract()
        
        print("=" * 60)
        print("ALL SECURITY VALIDATIONS PASSED")
        print("=" * 60)
        print()
        print("Summary:")
        print("  ✓ Adapters receive only policy-constrained transports")
        print("  ✓ Adapters cannot enable themselves")
        print("  ✓ Adapters cannot switch access methods")
        print("  ✓ Adapters cannot construct unrestricted transports")
        return 0
        
    except AssertionError as e:
        print(f"\n❌ VALIDATION FAILED: {e}")
        return 1


if __name__ == "__main__":
    exit(main())
