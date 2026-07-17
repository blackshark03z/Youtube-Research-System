# Domain Profile Guide

A domain profile supplies domain vocabulary and policy without changing core schemas. It identifies `domain_profile_id`, version, domain type, portable profile location, required research artifacts, and claim-status vocabulary.

The core Evidence Ledger remains domain-neutral. History may use VERIFIED, ATTRIBUTED, DISPUTED, UNSUPPORTED, and FALSE, while another domain may define a different controlled vocabulary.

Changing a profile requires explicit versioning. Never embed API credentials, private source material, scoring weights, or local absolute paths in a domain profile reference.
