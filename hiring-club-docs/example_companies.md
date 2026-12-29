# Companies for ATS Collection

This file lists companies whose job postings should be collected via their
ATS (Applicant Tracking System) integrations. Each company should be on its
own line with optional metadata.

Format:
- Company Name | careers_url | source_hint

## Technology Companies

Acme Corp | https://careers.acme.com | greenhouse
Example Tech Inc | https://jobs.example-tech.com | greenhouse
Innovation Labs | https://innovationlabs.com/careers | greenhouse

## Healthcare Organizations

HealthCare Plus | https://careers.healthcare-plus.org | greenhouse
MedTech Solutions | https://medtech.example/jobs | greenhouse

## Financial Services

FinServe Group | https://jobs.finserve.com | greenhouse
Capital Advisors | https://careers.capital-advisors.com | greenhouse

## Retail and E-Commerce

RetailCo | https://careers.retailco.com | greenhouse
EcommerceHub | https://jobs.ecommercehub.com | greenhouse

# Comments and blank lines are ignored

## Education and Non-Profit

Education Alliance | https://www.education-alliance.org/careers | greenhouse
NonProfit Foundation | https://foundation.example.org/jobs | greenhouse

---

Note: This is an example file. In production:
1. Verify each company's ATS integration is properly configured
2. Confirm the careers URL is correct and accessible
3. Ensure the source_hint matches a registered ATS adapter
4. Check that the company has granted permission for collection
5. Update the mapping registry if needed
