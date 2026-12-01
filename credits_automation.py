import os
import csv
import hashlib
import requests
import secrets
import string
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()

OUTPUT_CSV = f"cortex_cloud_inventory_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.csv"

def get_tenants_from_env():
    tenants = []
    index = 1
    while True:
        tenant_name = os.getenv(f"TENANT{index}_NAME")
        if not tenant_name:
            break

        tenants.append({
            "tenantName": tenant_name,
            "fqdn": os.getenv(f"TENANT{index}_FQDN"),
            "api_key_id": os.getenv(f"TENANT{index}_API_KEY_ID"),
            "api_key": os.getenv(f"TENANT{index}_API_KEY"),
            "key_type": os.getenv(f"TENANT{index}_KEY_TYPE", "standard").lower()
        })
        index += 1
    return tenants

def get_auth_headers(api_key_id, api_key, key_type):
    if key_type == "standard":
        return {
            "x-xdr-auth-id": str(api_key_id),
            "Authorization": api_key,
            "Content-Type": "application/json"
        }
    else:
        nonce = "".join([secrets.choice(string.ascii_letters + string.digits) for _ in range(64)])
        timestamp = int(datetime.now(timezone.utc).timestamp()) * 1000
        auth_key = f"{api_key}{nonce}{timestamp}".encode("utf-8")
        api_key_hash = hashlib.sha256(auth_key).hexdigest()

        return {
            "x-xdr-timestamp": str(timestamp),
            "x-xdr-nonce": nonce,
            "x-xdr-auth-id": str(api_key_id),
            "Authorization": api_key_hash,
            "Content-Type": "application/json"
        }

def get_cortex_asset_groups_map(tenant):
    """Fetches all asset groups and builds a dictionary mapping ID -> Name/Description"""
    clean_fqdn = tenant['fqdn'].replace('https://', '').rstrip('/')
    url = f"https://{clean_fqdn}/public_api/v1/asset-groups"

    group_map = {}
    search_from = 0
    page_size = 500

    while True:
        headers = get_auth_headers(tenant["api_key_id"], tenant["api_key"], tenant["key_type"])
        payload = {
            "request_data": {
                "search_from": search_from,
                "search_to": search_from + page_size
            }
        }

        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()

            resp_json = response.json()
            # Handle potential list encapsulation in the response
            if isinstance(resp_json, list) and len(resp_json) > 0:
                reply = resp_json[0].get("reply", {})
            else:
                reply = resp_json.get("reply", {})

            data = reply.get("data", [])
            if not data:
                break

            for group in data:
                group_id = group.get("XDM.ASSET_GROUP.ID") or group.get("group_id")
                if group_id is not None:
                    group_map[int(group_id)] = {
                        "name": group.get("XDM.ASSET_GROUP.NAME", ""),
                        "description": group.get("XDM.ASSET_GROUP.DESCRIPTION", "")
                    }

            if len(data) < page_size:
                break
            search_from += page_size

        except requests.exceptions.RequestException as e:
            print(f"Error fetching asset groups map: {e}")
            break

    return group_map

def get_cortex_account_assets_map(tenant):
    """
    Queries the Asset Inventory iteratively for the precise Cloud Account typenames to extract 
    their assigned asset_group_ids and provider tags. Returns a map of Account ID -> details.
    """
    clean_fqdn = tenant['fqdn'].replace('https://', '').rstrip('/')
    url = f"https://{clean_fqdn}/public_api/v1/assets"

    account_asset_map = {}
    page_size = 500

    # Cortex natively categorizes cloud accounts by these exact string typenames
    types_to_fetch = ["AWS Account", "GCP Project", "Azure Subscription", "OCI Tenant"]

    for asset_type in types_to_fetch:
        search_from = 0
        while True:
            headers = get_auth_headers(tenant["api_key_id"], tenant["api_key"], tenant["key_type"])
            payload = {
                "request_data": {
                    "filters": {
                        "AND": [
                            {
                                "SEARCH_FIELD": "xdm.asset.type.name",
                                "SEARCH_TYPE": "EQ",
                                "SEARCH_VALUE": asset_type
                            }
                        ]
                    },
                    "search_from": search_from,
                    "search_to": search_from + page_size
                }
            }

            try:
                response = requests.post(url, headers=headers, json=payload)
                response.raise_for_status()

                data = response.json().get("reply", {}).get("data", [])
                if not data:
                    break

                for asset in data:
                    account_id = asset.get("xdm.asset.realm")
                    group_ids = asset.get("xdm.asset.group_ids", [])
                    provider = asset.get("xdm.asset.provider", "")

                    if account_id:
                        account_asset_map[str(account_id)] = {
                            "group_ids": group_ids,
                            "provider": provider
                        }

                if len(data) < page_size:
                    break
                search_from += page_size

            except requests.exceptions.RequestException as e:
                print(f"Error fetching {asset_type} assets: {e}")
                break

    return account_asset_map

def get_cortex_instances(tenant):
    clean_fqdn = tenant['fqdn'].replace('https://', '').rstrip('/')
    url = f"https://{clean_fqdn}/public_api/v1/cloud_onboarding/get_instances"
    headers = get_auth_headers(tenant["api_key_id"], tenant["api_key"], tenant["key_type"])

    payload = {
        "request_data": {
            "filter_data": {
                "paging": {"from": 0, "to": 500},
                "filter": {
                    "AND": [
                        {
                            "SEARCH_FIELD": "STATUS",
                            "SEARCH_TYPE": "NEQ",
                            "SEARCH_VALUE": "PENDING"
                        }
                    ]
                }
            }
        }
    }

    try:
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        reply = response.json().get("reply", {})
        if isinstance(reply, dict) and "DATA" in reply:
             return reply["DATA"]
        elif isinstance(reply, list):
             return reply
        return []
    except requests.exceptions.RequestException as e:
        print(f"Error fetching instances for tenant {tenant['tenantName']}: {e}")
        return []

def get_cortex_accounts_for_instance(tenant, instance_id):
    clean_fqdn = tenant['fqdn'].replace('https://', '').rstrip('/')
    url = f"https://{clean_fqdn}/public_api/v1/cloud_onboarding/get_accounts"
    accounts = []
    search_from = 0
    page_size = 100

    while True:
        headers = get_auth_headers(tenant["api_key_id"], tenant["api_key"], tenant["key_type"])
        payload = {
            "request_data": {
                "instance_id": instance_id,
                "filter_data": {
                    "paging": {
                        "from": search_from,
                        "to": search_from + page_size
                    }
                }
            }
        }

        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()

            reply = response.json().get("reply", {})
            data = reply.get("DATA", []) if isinstance(reply, dict) else reply

            if not data:
                break

            accounts.extend(data)
            if len(data) < page_size:
                break
            search_from += page_size

        except requests.exceptions.RequestException as e:
            print(f"Error fetching accounts for instance {instance_id}: {e}")
            break

    return accounts

def generate_inventory_csv(tenants, output_filename):
    headers = [
        "accountId", "accountName", "cloudType", "totalCredits", 
        "tenantName", "status", 
        "groupId1", "groupName1", "groupDescription1",
        "groupId2", "groupName2", "groupDescription2",
        "groupId3", "groupName3", "groupDescription3"
    ]

    with open(output_filename, mode='w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=headers, extrasaction='ignore')
        writer.writeheader()

        for tenant in tenants:
            print(f"\nProcessing tenant: {tenant['tenantName']} (Using {tenant['key_type'].capitalize()} Auth)...")

            print("  Fetching Asset Groups mapping...")
            asset_group_map = get_cortex_asset_groups_map(tenant)

            print("  Fetching Cloud Account Inventory mapping...")
            account_asset_map = get_cortex_account_assets_map(tenant)

            instances = get_cortex_instances(tenant)
            print(f"  Found {len(instances)} active onboarding instances.")

            total_accounts_found = 0

            for instance in instances:
                instance_id = instance.get("id") or instance.get("instance_id")
                if not instance_id:
                    continue

                accounts = get_cortex_accounts_for_instance(tenant, instance_id)
                total_accounts_found += len(accounts)

                for acc in accounts:
                    account_id = str(acc.get("cloud_account_id") or acc.get("account_id"))

                    cloud_type = acc.get("cloud_provider", "")

                    row = {
                        "accountId": account_id,
                        "accountName": acc.get("account_name"),
                        "totalCredits": 0, 
                        "tenantName": tenant["tenantName"],
                        "status": acc.get("status", "unknown").lower()
                    }

                    # Merge Asset Groups data and fallback cloudType
                    if account_id in account_asset_map:
                        asset_info = account_asset_map[account_id]
                        if not cloud_type:
                            cloud_type = asset_info.get("provider", "")

                        group_ids = asset_info.get("group_ids", [])
                        for i in range(min(3, len(group_ids))):
                            g_id = int(group_ids[i])
                            row[f"groupId{i+1}"] = g_id
                            if g_id in asset_group_map:
                                row[f"groupName{i+1}"] = asset_group_map[g_id]["name"]
                                row[f"groupDescription{i+1}"] = asset_group_map[g_id]["description"]

                    row["cloudType"] = cloud_type.lower()
                    writer.writerow(row)

            print(f"Successfully processed {total_accounts_found} total accounts in {tenant['tenantName']}.")

    print(f"\nInventory successfully saved to {output_filename}")

if __name__ == "__main__":
    tenants_config = get_tenants_from_env()

    if not tenants_config:
        print("No tenant configurations found. Please verify your .env file.")
    else:
        print(f"Loaded {len(tenants_config)} tenant(s) from environment.")
        generate_inventory_csv(tenants_config, OUTPUT_CSV)
