# Security Policy

## Scope

This policy covers security issues in the BuildSight AI repository and its
maintained application code.

BuildSight AI processes architectural drawings and structured construction
data. Such inputs may contain confidential project information.

## Reporting a vulnerability

Please do not disclose exploitable vulnerabilities in public issues.

Use GitHub's private vulnerability reporting feature if it is enabled for this
repository. Otherwise, contact the repository maintainer privately through
GitHub and request a secure reporting channel.

Include:

- A description of the affected component.
- The impact and potential attack scenario.
- Reproduction steps or a proof of concept that does not expose real data.
- Relevant versions, commits, and environment details.
- Any suggested mitigation.

Do not include real credentials, API keys, confidential drawings, or personal
information in a report.

## Sensitive data handling

- Keep `.env` and credentials out of version control.
- Do not commit uploaded drawings or confidential project data.
- Treat generated reports and local databases as potentially sensitive.
- Validate and constrain untrusted document and geometry inputs.
- Avoid logging secrets or sensitive document contents.

## Response

Reports will be reviewed by the repository maintainer. Remediation priority
will depend on severity, exploitability, and impact.

This policy does not represent a formal security certification or a guaranteed
response-time commitment.
