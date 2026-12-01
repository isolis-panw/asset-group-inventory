# Cortex Cloud Inventory Script

A Python automation script designed to capture cloud account inventory across multiple Cortex Cloud tenants, aggregate workload consumption metrics, and correlate dynamic Asset Group memberships into a consolidated CSV report.

## Overview

This tool replicates and modernizes the legacy Prisma Cloud tenant inventory script for Cortex Cloud environments. It enables security and operations teams to:

* Aggregate cloud account onboarding state across all corporate and business unit tenants.
* Identify cloud accounts inadvertently onboarded into multiple tenants to support deduplication and triage.
* Audit billable workload consumption per account using Cortex Cloud Consumption APIs.
* Map dynamic Asset Groups to onboarded accounts while prioritizing business-unit-specific groups over default system groups.

## Prerequisites

* Python 3.8 or higher
* Required Python libraries:
  
  * `requests`
  * `python-dotenv`

Install dependencies using pip:

```bash
pip install requests python-dotenv
```

## Configuration

The script dynamically reads tenant configurations from environment variables. Tenants are enumerated sequentially starting from `TENANT1_`.

### Local Execution (.env)

For local testing and administration, define your tenant parameters in a `.env` file in the project root:

```bash
# Tenant 1: Corporate Development
TENANT1_NAME="Corp Dev"
TENANT1_FQDN=""
TENANT1_API_KEY_ID="1"
TENANT1_API_KEY="YOUR_KEY_VALUE"
TENANT1_KEY_TYPE="standard"

# Tenant 2: Production Tenant
TENANT2_NAME="Corp Prod"
TENANT2_FQDN=""
TENANT2_API_KEY_ID="2"
TENANT2_API_KEY="YOUR_KEY_VALUE"
TENANT2_KEY_TYPE="advanced"
```

Configuration parameters per tenant:

* `TENANT<n>_NAME`: The human-readable label identifying the tenant in the report.
* `TENANT<n>_FQDN`: The fully qualified domain name of the Cortex tenant API gateway.
* `TENANT<n>_API_KEY_ID`: The numeric ID associated with the API key.
* `TENANT<n>_API_KEY`: The secret API key string.
* `TENANT<n>_KEY_TYPE`: Authentication scheme, either `standard` (raw key) or `advanced` (HMAC SHA-256 with nonce and UTC timestamp).

### Azure DevOps Pipeline Integration

When deploying as an automated pipeline task, store secrets as pipeline variables and map them to environment variables in your YAML pipeline definition:

```yaml
steps:
- task: PythonScript@0
  inputs:
    scriptSource: 'filePath'
    scriptPath: 'cortex_inventory.py'
  env:
    TENANT1_NAME: $(Tenant1_Name)
    TENANT1_FQDN: $(Tenant1_FQDN)
    TENANT1_API_KEY_ID: $(Tenant1_KeyID)
    TENANT1_API_KEY: $(Tenant1_KeySecret)
    TENANT1_KEY_TYPE: "standard"
```

## Running the Script

Execute the script from the directory containing your `.env` file:

```bash
python3 cortex_inventory.py
```

The script generates a timestamped CSV file in the current working directory: `cortex_cloud_inventory_YYYY-MM-DD_HH-MM-SS.csv`

## Output Schema &amp; Field Definitions


| Column | Field Name          | Description                                                                                                           |
| ------ | ------------------- | --------------------------------------------------------------------------------------------------------------------- |
| A      | `accountId`         | The native Cloud Service Provider account identifier (e.g., AWS Account ID, Azure Subscription GUID, GCP Project ID). |
| B      | `accountName`       | The human-readable account name registered within the cloud provider.                                                 |
| C      | `cloudType`         | The cloud provider classification (`aws`, `azure`, `gcp`, `oci`).                                                     |
| D      | `totalWorkloads`    | Total billable workload units consumed by the account, retrieved from the Cloud Consumption Dashboard API.            |
| E      | `tenantName`        | The Cortex Cloud tenant hosting the onboarding registration.                                                          |
| F      | `status`            | Current operational state in Cortex Cloud (`enabled` or `disabled`).                                                  |
| G      | `groupId1`          | Numeric identifier for the primary, business-unit-specific Asset Group.                                               |
| H      | `groupName1`        | Name of the primary business-unit-specific Asset Group.                                                               |
| I      | `groupDescription1` | Description or metadata for the primary Asset Group.                                                                  |
| J      | `groupId2`          | Identifier for secondary or out-of-the-box system Asset Groups.                                                       |
| K      | `groupName2`        | Name of secondary Asset Group.                                                                                        |
| L      | `groupDescription2` | Description of secondary Asset Group.                                                                                 |
| M      | `groupId3`          | Identifier for tertiary Asset Group.                                                                                  |
| N      | `groupName3`        | Name of tertiary Asset Group.                                                                                         |
| O      | `groupDescription3` | Description of tertiary Asset Group.                                                                                  |


## Technical Architecture &amp; Prisma Parity

Cortex Cloud operates differently from Prisma Cloud across multiple subsystems. The script bridges these architectural changes:

* Three-Way API Correlation: Prisma Cloud exposed account details, credits, and groups in a single flat endpoint. Cortex Cloud manages these across distinct services. The script fetches onboarding records (`/public_api/v1/cloud_onboarding/get_accounts`), correlates with the unified asset inventory (`/public_api/v1/assets`), and resolves group metadata (`/public_api/v1/asset-groups`).
* Workload-Based Metering: Cortex replaces Prisma credit consumption with normalized workload units. The script queries `/platform/cloud-consumption/v1/details/` to retrieve actual host, container, and serverless workload tallies per account.
* Dynamic Asset Group Sorting: Cortex Asset Groups are dynamic search queries rather than static account labels. To ensure administrative visibility, the script sorts group memberships to place BU-specific administrative groups into columns G through I, pushing generic out-of-the-box groups (such as `Asset group for AWS, Azure & GCP`) to subsequent columns.
* Pending Instance Filtering: Cloud accounts currently in a provisioning phase return HTTP 500 errors if queried before CSP template deployment finishes. The script automatically applies a status exclusion (`STATUS NEQ PENDING`) to onboarding instance queries.
* Dual Authentication Handling: Supports both Standard API authentication and Advanced cryptographic hashing (SHA-256 signature calculated per request using nonce and millisecond UTC timestamps).