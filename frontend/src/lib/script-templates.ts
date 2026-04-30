export const SCRIPT_TEMPLATES = {
  python: {
    general: `import sys
import json
import os
import logging

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs (Environment Variables)
        device_ip = os.environ.get('DEVICE_IP')
        username = os.environ.get('CREDENTIAL_USERNAME')
        password = os.environ.get('CREDENTIAL_PASSWORD')
        
        if not device_ip:
            raise ValueError("DEVICE_IP environment variable is missing")

        # 2. Perform Logic (Example: API Call)
        logging.info(f"Connecting to {device_ip}...")
        
        # ... Your logic here ...
        # response = requests.get(...)
        # response.raise_for_status()
        
        # 3. Output Success Result
        result = {
            "status": "success",
            "data": {"version": "1.0.0", "uptime": 12345}
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except Exception as e:
        # 4. Handle Errors
        error_info = {
            "error": type(e).__name__,
            "message": str(e),
            "details": getattr(e, 'response', {}).text if hasattr(e, 'response') else None
        }
        
        # Log readable error
        logging.error(f"Execution failed: {str(e)}")
        
        # Print structured error to stderr for Validator
        sys.stderr.write(json.dumps(error_info))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    meraki: `import sys
import json
import os
import logging
import meraki

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        api_key = os.environ.get('CREDENTIAL_API_TOKEN')
        
        if not api_key:
            raise ValueError("CREDENTIAL_API_TOKEN environment variable is missing")

        # 2. Initialize Dashboard API
        dashboard = meraki.DashboardAPI(
            api_key=api_key,
            suppress_logging=True,
            print_console=False
        )

        # 3. Perform Logic
        # Example: Get organizations
        # orgs = dashboard.organizations.getOrganizations()
        
        # 4. Output Success Result
        result = {
            "status": "success",
            "data": {} # orgs
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except meraki.exceptions.APIError as e:
        # Handle Meraki API Errors
        error_data = {
            "type": "MerakiAPIError",
            "message": str(e),
            "status": e.status,
            "errors": e.message["errors"] if "errors" in e.message else None
        }
        logging.error(f"Meraki API Error: {str(e)}")
        sys.stderr.write(json.dumps(error_data))
        sys.exit(1)
        
    except Exception as e:
        # Handle General Errors
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": type(e).__name__, "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    solarwinds: `import sys
import json
import os
import logging
from orionsdk import SwisClient
import requests

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        hostname = os.environ.get('DEVICE_HOSTNAME') or os.environ.get('DEVICE_IP')
        username = os.environ.get('CREDENTIAL_USERNAME')
        password = os.environ.get('CREDENTIAL_PASSWORD')
        
        if not hostname:
            raise ValueError("Device hostname/IP is missing")

        # 2. Initialize SWIS Client
        swis = SwisClient(hostname, username, password)

        # 3. Perform Logic (SWQL Query)
        # query = "SELECT NodeID, Caption FROM Orion.Nodes"
        # results = swis.query(query)
        
        # 4. Output Success Result
        result = {
            "status": "success",
            "data": {} # results
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except Exception as e:
        # Handle Errors
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": "SolarWindsError", "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    infoblox: `import sys
import json
import os
import logging
import requests

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        host = os.environ.get('DEVICE_IP')
        username = os.environ.get('CREDENTIAL_USERNAME')
        password = os.environ.get('CREDENTIAL_PASSWORD')
        
        url = f"https://{host}/wapi/v2.12/" # Adjust WAPI version as needed

        # 2. Perform Logic
        # response = requests.get(
        #     f"{url}network",
        #     auth=(username, password),
        #     verify=False
        # )
        # response.raise_for_status()
        
        # 3. Output Success Result
        result = {
            "status": "success",
            "data": {} # response.json()
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except requests.exceptions.HTTPError as e:
        # Handle WAPI Errors
        try:
            wapi_error = e.response.json()
            logging.error(f"WAPI Error: {wapi_error}")
            sys.stderr.write(json.dumps(wapi_error))
        except:
            logging.error(f"HTTP Error: {str(e)}")
            sys.stderr.write(json.dumps({"error": str(e)}))
        sys.exit(1)
        
    except Exception as e:
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": type(e).__name__, "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    cisco_ios: `import sys
import json
import os
import logging
from netmiko import ConnectHandler

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        device_ip = os.environ.get('DEVICE_IP')
        username = os.environ.get('CREDENTIAL_USERNAME')
        password = os.environ.get('CREDENTIAL_PASSWORD')
        
        if not device_ip:
            raise ValueError("DEVICE_IP environment variable is missing")

        device_params = {
            'device_type': 'cisco_ios',
            'host': device_ip,
            'username': username,
            'password': password,
        }

        # 2. Connect to Device
        logging.info(f"Connecting to {device_ip}...")
        with ConnectHandler(**device_params) as net_connect:
            # 3. Perform Logic
            output = net_connect.send_command("show version")
            
            # 4. Output Success Result
            result = {
                "status": "success",
                "data": {"output": output}
            }
            print(json.dumps(result, indent=2))
        
        sys.exit(0)

    except Exception as e:
        # Handle Errors
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": type(e).__name__, "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    arista_eos: `import sys
import json
import os
import logging
import pyeapi

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        device_ip = os.environ.get('DEVICE_IP')
        username = os.environ.get('CREDENTIAL_USERNAME')
        password = os.environ.get('CREDENTIAL_PASSWORD')
        
        if not device_ip:
            raise ValueError("DEVICE_IP environment variable is missing")

        # 2. Connect to Device (eAPI)
        logging.info(f"Connecting to {device_ip} via eAPI...")
        
        # Create connection
        node = pyeapi.connect(
            transport='https',
            host=device_ip,
            username=username,
            password=password,
            return_node=True
        )

        # 3. Perform Logic
        # Execute 'show version'
        output = node.enable(['show version'])
        
        # 4. Output Success Result
        result = {
            "status": "success",
            "data": output[0]['result']
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except pyeapi.eapilib.ConnectionError as e:
        logging.error(f"Connection failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": "ConnectionError", "message": str(e)}))
        sys.exit(1)
        
    except pyeapi.eapilib.CommandError as e:
        logging.error(f"Command failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": "CommandError", "message": str(e), "commands": e.commands}))
        sys.exit(1)

    except Exception as e:
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": type(e).__name__, "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`,
    mist_api: `import sys
import json
import os
import logging
import requests

# Configure logging to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    try:
        # 1. Get Inputs
        api_token = os.environ.get('CREDENTIAL_API_TOKEN')
        org_id = os.environ.get('MIST_ORG_ID') # Or pass via other means
        
        if not api_token:
            raise ValueError("CREDENTIAL_API_TOKEN environment variable is missing")

        # 2. Setup Request
        url = "https://api.mist.com/api/v1/self" # Example endpoint
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Token {api_token}"
        }

        # 3. Perform Logic
        logging.info(f"Querying Mist API...")
        response = requests.get(url, headers=headers)
        
        # Check for HTTP errors
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as e:
            # Handle Mist API Errors (JSON body)
            try:
                error_data = response.json()
                logging.error(f"Mist API Error: {error_data}")
                sys.stderr.write(json.dumps(error_data))
            except:
                logging.error(f"HTTP Error: {str(e)}")
                sys.stderr.write(json.dumps({"error": str(e)}))
            sys.exit(1)

        # 4. Output Success Result
        result = {
            "status": "success",
            "data": response.json()
        }
        print(json.dumps(result, indent=2))
        sys.exit(0)

    except Exception as e:
        logging.error(f"Execution failed: {str(e)}")
        sys.stderr.write(json.dumps({"error": type(e).__name__, "message": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
`
  },
  ansible: {
    general: `---
- name: General Playbook
  hosts: all
  gather_facts: no
  
  tasks:
    - name: Ping device
      ping:

    - name: Print message
      debug:
        msg: "Hello from Ansible"
`,
    cisco_ios: `---
- name: Cisco IOS Playbook
  hosts: all
  gather_facts: no
  connection: network_cli
  
  tasks:
    - name: Run show version
      cisco.ios.ios_command:
        commands: show version
      register: result
      # Custom failure condition
      failed_when: "'Invalid input' in result.stdout[0]"

    - name: Print result
      debug:
        var: result.stdout
`,
    arista_eos: `---
- name: Arista EOS Playbook
  hosts: all
  gather_facts: no
  connection: httpapi  # Use httpapi for eAPI
  vars:
    ansible_network_os: arista.eos.eos
    ansible_connection: httpapi
    ansible_httpapi_use_ssl: yes
    ansible_httpapi_validate_certs: no
  
  tasks:
    - name: Run show version
      arista.eos.eos_command:
        commands: show version
      register: result

    - name: Print result
      debug:
        var: result.stdout
`
  }
};

export const TEMPLATE_OPTIONS = [
  { label: "General Python Template", value: "python-general", type: "python" },
  { label: "Cisco IOS (Netmiko)", value: "python-cisco_ios", type: "python" },
  { label: "Arista EOS (pyeapi)", value: "python-arista_eos", type: "python" },
  { label: "Mist API (Python)", value: "python-mist_api", type: "python" },
  { label: "Meraki (Python SDK)", value: "python-meraki", type: "python" },
  { label: "SolarWinds (Orion SDK)", value: "python-solarwinds", type: "python" },
  { label: "Infoblox (WAPI)", value: "python-infoblox", type: "python" },
  { label: "General Ansible Playbook", value: "ansible-general", type: "ansible" },
  { label: "Cisco IOS (Ansible)", value: "ansible-cisco_ios", type: "ansible" },
  { label: "Arista EOS (Ansible)", value: "ansible-arista_eos", type: "ansible" },
];
