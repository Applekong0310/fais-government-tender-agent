"""Data structures representing the company profile, MOF codes, and capabilities."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MofCertificate:
    valid_from: str
    valid_to: str


@dataclass(frozen=True)
class CompanyProfile:
    name: str
    registration_number: str
    main_industry: str
    address: str
    phone: str
    email: str
    website: str
    mof_certificate: MofCertificate


@dataclass(frozen=True)
class Capability:
    id: str
    name: str


@dataclass(frozen=True)
class MofCode:
    code: str
    description: str
