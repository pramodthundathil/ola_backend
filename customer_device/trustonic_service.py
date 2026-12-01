# customer_device/trustonic_service.py
import requests
import logging
from django.conf import settings

logger = logging.getLogger(__name__)


class TrustonicService:
    """
    Trustonic / EQuality Device Management Integration Service.
    Handles device inventory uploading and querying via EQuality Express Proxy and direct Trustonic API.
    """

    def __init__(self):
        import os as _os
        self.proxy_url = getattr(settings, 'TRUSTONIC_PROXY_URL', None) or _os.environ.get('TRUSTONIC_PROXY_URL', 'http://localhost:3005')
        self.proxy_url = self.proxy_url.rstrip('/')

        self.base_url = getattr(settings, 'TRUSTONIC_BASE_URL', 'https://hbm-api.solucionfaas.com').rstrip('/')
        self.v2_base_url = getattr(
            settings,
            'TRUSTONIC_V2_BASE_URL',
            self.base_url
        ).rstrip('/')
        self.api_key = getattr(
            settings,
            'TRUSTONIC_API_KEY',
            'rFNjmlzBlByDeFm7kOP7vlofuWZOj6aV714R+Yc05hRIOh/VbV300VkrGZ0v4bKTz32J9oEZbq1so8SdygtCDQ=='
        )
        self.access_token = None

    def get_token(self, force_refresh=False):
        """Fetch active token from EQuality Proxy or directly from Trustonic Auth API"""
        try:
            # 1. Try fetching from EQuality Proxy first
            proxy_token_url = f"{self.proxy_url}/api/token/refresh" if force_refresh else f"{self.proxy_url}/api/token"
            try:
                resp = requests.post(proxy_token_url, timeout=5) if force_refresh else requests.get(proxy_token_url, timeout=5)
                if resp.ok:
                    data = resp.json()
                    if data.get('success') and data.get('token'):
                        self.access_token = data['token']
                        return self.access_token
            except Exception as e:
                logger.debug(f"[Trustonic] Proxy token endpoint unavailable, using direct API: {e}")

            # 2. Fallback to direct Trustonic Auth API
            if not self.api_key:
                logger.error("[Trustonic] API Key not configured")
                return None

            auth_url = "https://api.cloud.trustonic.com/api/v1/authorization/token"
            headers = {'apiKey': self.api_key}
            response = requests.post(auth_url, headers=headers, timeout=15)
            response.raise_for_status()

            data = response.json()
            self.access_token = data.get('token')
            return self.access_token

        except Exception as e:
            logger.error(f"[Trustonic] Error getting authentication token: {e}")
            return None

    def _format_device_list(self, devices):
        """
        Format devices into official Trustonic API deviceList payload:
        {
          "deviceList": [
            {
              "deviceType": "mobile",
              "idType": "imei",
              "additionalInfo": { "imei2": "", "expiry": 0 },
              "serviceList": [{ "serviceTenure": "", "paymentMethod": "postpaid", "serviceName": "DeviceFinancing" }],
              "deviceUid": "imei",
              "reloadDays": 0
            }
          ]
        }
        """
        if isinstance(devices, dict) and "deviceList" in devices:
            return devices

        formatted_items = []
        raw_list = devices.get("devices", []) if isinstance(devices, dict) else (devices if isinstance(devices, list) else [devices])

        for item in raw_list:
            if not isinstance(item, dict):
                item = {"deviceUid": str(item)}

            device_uid = str(item.get("deviceUid") or item.get("imei1") or item.get("imei") or "")
            device_obj = {
                "deviceUid": device_uid,
                "idType": item.get("idType", "imei"),
                "deviceType": item.get("deviceType", "smartphone"),
            }

            imei2 = item.get("imei2") or (item.get("additionalInfo", {}).get("imei2") if isinstance(item.get("additionalInfo"), dict) else None)
            expiry = item.get("expiry") or (item.get("additionalInfo", {}).get("expiry") if isinstance(item.get("additionalInfo"), dict) else None)

            add_info = {}
            if imei2:
                add_info["imei2"] = str(imei2)
            if expiry:
                add_info["expiry"] = str(expiry)

            if add_info:
                device_obj["additionalInfo"] = add_info

            if item.get("serviceList"):
                device_obj["serviceList"] = item["serviceList"]
            else:
                device_obj["serviceList"] = [
                    {
                        "serviceName": item.get("serviceName", "DeviceFinancing")
                    }
                ]

            if item.get("reloadDays"):
                device_obj["reloadDays"] = item["reloadDays"]

            formatted_items.append(device_obj)

        return {"deviceList": formatted_items}

    def upload_inventory(self, devices, tenant_id=None):
        """
        Upload device inventory to Trustonic using official /api/v1/inventory/upload schema.

        Args:
            devices (list or dict): Device data or list of device items
            tenant_id (str): Optional tenant ID header

        Returns:
            dict: {'success': bool, 'data': dict, 'error': str}
        """
        payload = self._format_device_list(devices)
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/inventory/upload"
            logger.info(f"[Trustonic] Uploading inventory via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, json=payload, headers=headers, timeout=15)
            
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                logger.info(f"[Trustonic] Inventory upload via proxy succeeded: {res_data}")
                return {"success": True, "data": res_data}
            else:
                logger.warning(f"[Trustonic] Proxy returned status {resp.status_code}: {res_data}")
        except Exception as e:
            logger.info(f"[Trustonic] Proxy unavailable, attempting direct upload: {e}")

        # 2. Fallback: Direct Trustonic V1 API (/api/v1/inventory/upload)
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.base_url}/inventory/upload"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Forwarding inventory upload directly to: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)
            
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct inventory upload failed: {e}")
            return {"success": False, "error": str(e)}

    def query_devices(self, imei=None, tenant_id=None, query_payload=None):
        """
        Query device status in Trustonic.
        """
        payload = query_payload or {}
        if imei and 'imei' not in payload and 'deviceUid' not in payload:
            payload['imei'] = imei

        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/query/devices"
            resp = requests.post(proxy_endpoint, json=payload, headers=headers, timeout=15)
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] Query proxy unavailable, attempting direct query: {e}")

        # 2. Fallback: Direct Trustonic API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.base_url}/query/devices"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct device query failed: {e}")
            return {"success": False, "error": str(e)}

    def enroll_device(self, imei, device_model=None, customer_email=None, serial_number=None, imei2=None, tenant_id=None):
        """
        Enrolls/registers device with Trustonic during customer device enrollment.
        """
        device_data = {
            "deviceUid": imei,
            "deviceType": "mobile",
            "idType": "imei",
            "additionalInfo": {
                "imei2": imei2 or "",
                "expiry": 0
            },
            "serviceList": [
                {
                    "serviceTenure": "",
                    "paymentMethod": "postpaid",
                    "serviceName": "DeviceFinancing"
                }
            ],
            "reloadDays": 0
        }
        res = self.upload_inventory([device_data], tenant_id=tenant_id)
        if res.get('success'):
            return {
                'success': True,
                'enrollment_id': f"EQ-{imei}",
                'qr_code': f"https://api.cloud.trustonic.com/enroll/{imei}",
                'enrollment_link': f"https://api.cloud.trustonic.com/enroll/{imei}",
                'data': res.get('data'),
                'error': None
            }
        else:
            return {
                'success': False,
                'error': res.get('error', 'Trustonic device upload failed')
            }

    def query_inventory(self, tenant_id=None):
        """
        Query device inventory metrics from Trustonic (/api/v1/query/inventory).
        Response structure:
        {
          "serviceDeviceCount": 0,
          "idleDeviceCount": 0,
          "tenantName": "string",
          "totalDeviceCount": 0
        }
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/query/inventory"
            logger.info(f"[Trustonic] Querying inventory via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, headers=headers, timeout=15)
            if not resp.ok:
                resp = requests.get(proxy_endpoint, headers=headers, timeout=15)
            
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] Inventory query proxy unavailable, attempting direct call: {e}")

        # 2. Fallback: Direct Trustonic V1 API (/api/v1/query/inventory)
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.base_url}/query/inventory"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Querying inventory directly: {direct_url}")
            resp = requests.post(direct_url, headers=direct_headers, timeout=15)
            if not resp.ok:
                resp = requests.get(direct_url, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct inventory query failed: {e}")
            return {"success": False, "error": str(e)}

    def _normalize_state_name(self, raw_state):
        if not raw_state:
            return "ALL"
        s = str(raw_state).strip().lower()
        mapping = {
            "idle": "Idle",
            "released": "Released",
            "readyforuse": "Ready For Use",
            "ready_for_use": "Ready For Use",
            "ready for use": "Ready For Use",
            "active": "Active",
            "enrolled": "Enrolled",
            "locked": "Locked",
            "protected": "Protected",
            "delivered": "Delivered",
            "all": "ALL"
        }
        return mapping.get(s, raw_state.capitalize())

    def query_state_v1(self, state_name="ALL", page_num=0, page_size=1000, tenant_id=None):
        """
        Query device state in Trustonic V1 API (GET /api/v1/query/state?stateName={stateName}).
        ENUM {Idle, Released, Ready For Use, Active, Enrolled, Locked, Protected, Delivered, ALL}
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        norm_state = self._normalize_state_name(state_name)

        params = {
            "stateName": norm_state,
            "pageNum": page_num if page_num is not None else 0,
            "pageSize": page_size if page_size is not None else 1000
        }

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v1/query/state"
            logger.info(f"[Trustonic] Querying V1 state via proxy: {proxy_endpoint} with params={params}")
            resp = requests.get(proxy_endpoint, params=params, headers=headers, timeout=15)
            
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] V1 State query proxy unavailable, attempting direct query: {e}")

        # 2. Direct Trustonic V1 API (/api/v1/query/state)
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = "https://api.cloud.trustonic.com/api/v1/query/state"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Querying V1 state directly: {direct_url} with params={params}")
            resp = requests.get(direct_url, params=params, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V1 state query failed: {e}")
            return {"success": False, "error": str(e)}

    def query_state_v2(self, state_name="all", page_num=1, page_size=1000, tenant_id=None):
        """
        Query device state in Trustonic V2 API (GET /api/v2/query/state?stateName={stateName}).
        ENUM {idle, readyForUse, enrolled, active, locked, released, protected, delivered, all}
        Special Case: Uses old Trustonic V2 API base URL (https://api.cloud.trustonic.com/api/v2/query/state).
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        params = {
            "stateName": state_name or "all",
            "pageNum": page_num if (page_num is not None and int(page_num) >= 1) else 1,
            "pageSize": page_size if page_size is not None else 1000
        }

        # 1. Try EQuality Express proxy endpoint first
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v2/query/state"
            logger.info(f"[Trustonic] Querying V2 state via proxy: {proxy_endpoint} with params={params}")
            resp = requests.get(proxy_endpoint, params=params, headers=headers, timeout=15)
            
            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] V2 State query proxy unavailable, attempting direct query: {e}")

        # 2. Special Case: Direct Trustonic V2 API (/api/v2/query/state) using old base URL
        try:
            token = self.get_token()
            direct_url = "https://api.cloud.trustonic.com/api/v2/query/state"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic Special Case] Querying V2 state directly via old API base URL: {direct_url} with params={params}")
            resp = requests.get(direct_url, params=params, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 state query failed: {e}")
            return {"success": False, "error": str(e)}

    def notify_device(self, message_list, tenant_id=None):
        """
        Send notification or warning message to device in Trustonic (/api/v1/device/notify/).
        Payload format:
        {
          "messageList": [
             {
                "deviceUid": "453700000000101",
                "notificationType": "HEADSUP",
                "notificationTitle": "Payment Reminder-1",
                "notificationMessage": "Reminder for the Payment"
             }
          ]
        }
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        payload = {
            "messageList": message_list
        }

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v1/device/notify"
            logger.info(f"[Trustonic] Sending device notification via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, json=payload, headers=headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] Device notification proxy unavailable, attempting direct call: {e}")

        # 2. Fallback: Direct Trustonic V1 API (/api/v1/device/notify)
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.base_url}/device/notify"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Sending device notification directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct device notification failed: {e}")
            return {"success": False, "error": str(e)}

    def query_devices_v2(self, device_list, tenant_id=None):
        """
        Query detailed device state, parameters and metrics from Trustonic V2 API (/api/v2/query/devices).
        Payload format:
        {
          "deviceList": [
             {
                "deviceUid": "453700000000101"
             }
          ]
        }
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        payload = {
            "deviceList": device_list
        }

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v2/query/devices"
            logger.info(f"[Trustonic] Querying V2 devices details via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, json=payload, headers=headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] V2 devices query proxy unavailable, attempting direct call: {e}")

        # 2. Fallback: Direct Trustonic V2 API (/api/v2/query/devices)
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.v2_base_url}/query/devices"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Querying V2 devices details directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 devices query failed: {e}")
            return {"success": False, "error": str(e)}

    def query_devices_v1(self, device_list, tenant_id=None):
        """
        Query device state and details from HBM / Trustonic API (/v1/hbm or /api/v1/query/devices).
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        formatted_devices = []
        if isinstance(device_list, list):
            for d in device_list:
                if isinstance(d, dict):
                    formatted_devices.append({"deviceUid": str(d.get("deviceUid") or d.get("imei") or "")})
                else:
                    formatted_devices.append({"deviceUid": str(d)})
        elif isinstance(device_list, dict):
            formatted_devices.append({"deviceUid": str(device_list.get("deviceUid") or device_list.get("imei") or "")})
        else:
            formatted_devices.append({"deviceUid": str(device_list)})

        hbm_payload = {
            "service": {
                "code": "QUERY_DEVICES",
                "variant": "A"
            },
            "data": {
                "deviceList": formatted_devices
            }
        }

        # 1. Try EQuality Express proxy endpoint
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v1/query/devices"
            logger.info(f"[Trustonic] Querying V1 devices details via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, json=hbm_payload, headers=headers, timeout=15)

            try:
                res_data = resp.json()
                if isinstance(res_data, dict) and "dataResponse" in res_data:
                    res_data = res_data["dataResponse"]
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
        except Exception as e:
            logger.info(f"[Trustonic] V1 devices query proxy unavailable, attempting direct call: {e}")

        # 2. Direct HBM API (/v1/hbm)
        try:
            token = self.get_token()
            direct_url = f"{self.base_url}/v1/hbm"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Querying V1 devices details directly: {direct_url}")
            resp = requests.post(direct_url, json=hbm_payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
                if isinstance(res_data, dict) and "dataResponse" in res_data:
                    res_data = res_data["dataResponse"]
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V1 devices query failed: {e}")
            return {"success": False, "error": str(e)}

    def upload_inventory_hbm(self, device_list: list, tenant_id: str = None) -> dict:
        """
        Uploads devices to inventory via HBM INVENTORY_UPLOAD endpoint.
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        formatted_devices = []
        for d in device_list:
            if isinstance(d, dict):
                formatted_devices.append({
                    "deviceType": d.get("deviceType", "smartphone"),
                    "idType": d.get("idType", "imei"),
                    "deviceUid": str(d.get("deviceUid") or d.get("imei") or "")
                })
            else:
                formatted_devices.append({
                    "deviceType": "smartphone",
                    "idType": "imei",
                    "deviceUid": str(d)
                })

        payload = {
            "service": {
                "code": "INVENTORY_UPLOAD",
                "variant": "A"
            },
            "data": {
                "deviceList": formatted_devices
            }
        }

        # 1. Try local Express proxy first
        try:
            proxy_endpoint = f"{self.proxy_url}/api/v1/inventory/upload"
            logger.info(f"[Trustonic] Uploading inventory via proxy: {proxy_endpoint}")
            resp = requests.post(proxy_endpoint, json=payload, headers=headers, timeout=15)
            if resp.ok:
                try:
                    return {"success": True, "data": resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": resp.text}}
        except Exception as e:
            logger.info(f"[Trustonic] Express proxy unavailable for inventory upload ({e}), falling back to direct API")

        # 2. Direct HBM API fallback
        try:
            token = self.get_token()
            direct_url = f"{self.base_url}/v1/hbm"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Uploading inventory directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)
            try:
                res_data = resp.json()
                if isinstance(res_data, dict) and "dataResponse" in res_data:
                    res_data = res_data["dataResponse"]
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}
        except Exception as e:
            logger.exception(f"[Trustonic] Direct inventory upload failed: {e}")
            return {"success": False, "error": str(e)}

    def activate_service_v2(self, payload: dict, tenant_id: str = None) -> dict:
        """
        Activates V2 service for devices in Telecom Platform inventory via POST /api/v2/service/activate
        """
        import json as _json

        # Enforce official Trustonic schema types on payload
        for _dev in payload.get("deviceList", []):
            for _svc in _dev.get("serviceList", []):
                # serviceTenure: string
                if "serviceTenure" in _svc and _svc["serviceTenure"] is not None:
                    _svc["serviceTenure"] = str(_svc["serviceTenure"])
                # paymentMethod: string
                if "paymentMethod" in _svc and _svc["paymentMethod"] is not None:
                    _svc["paymentMethod"] = str(_svc["paymentMethod"])
                if "reloadDays" in _svc and _svc["reloadDays"] is not None:
                    try:
                        _svc["reloadDays"] = int(_svc["reloadDays"])
                    except:
                        pass

                if _svc.get("serviceName") != "deviceFinancing":
                    _svc.pop("paymentMethod", None)
                    _svc.pop("reloadDays", None)
                else:
                    if _svc.get("paymentMethod") != "prepaid":
                        _svc.pop("reloadDays", None)
            
            for _int_field in ("reloadTime", "contractId", "workflowId"):
                if _int_field in _dev and _dev[_int_field] is not None:
                    try:
                        _dev[_int_field] = int(_dev[_int_field])
                    except (ValueError, TypeError):
                        _dev[_int_field] = 0

        logger.info(f"[Trustonic] V2 service activate payload: {_json.dumps(payload)}")

        # Try local Express Node.js proxy first
        try:
            proxy_url = f"{self.proxy_url}/api/v2/service/activate"
            headers = {"Content-Type": "application/json"}
            if tenant_id:
                headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Calling Node.js proxy for V2 service activation: {proxy_url}")
            proxy_resp = requests.post(proxy_url, json=payload, headers=headers, timeout=10)

            if proxy_resp.ok:
                try:
                    proxy_data = proxy_resp.json()
                    # Don't return as success if Trustonic itself reported FAILED
                    if proxy_data.get("serviceOrderStatus") == "FAILED":
                        logger.warning(f"[Trustonic] Proxy forwarded a FAILED Trustonic response: {proxy_data}")
                        return {"success": False, "error": "Trustonic service activation failed", "data": proxy_data}
                    return {"success": True, "data": proxy_data}
                except Exception:
                    return {"success": True, "data": {"message": proxy_resp.text}}
            else:
                logger.warning(f"[Trustonic] Proxy returned status {proxy_resp.status_code}, falling back to direct API")
        except Exception as px_err:
            logger.warning(f"[Trustonic] Express proxy failed/unreachable ({px_err}), falling back to direct API")

        # Fallback to direct Trustonic API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.v2_base_url}/service/activate"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            print("[DEBUG trustonic_service] Direct V2 activate final payload:", _json.dumps(payload))
            logger.info(f"[Trustonic] Activating V2 service directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)


            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 service activation failed: {e}")
            return {"success": False, "error": str(e)}

    def lock_device_v1(self, payload: dict, tenant_id: str = None) -> dict:
        """
        Locks device via POST /api/v1/device/lockMessage (or /api/v1/device/lock)
        """
        # Try local Express Node.js proxy first
        try:
            proxy_url = f"{self.proxy_url}/api/v1/device/lockMessage"
            headers = {"Content-Type": "application/json"}
            if tenant_id:
                headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Calling Node.js proxy for device lockMessage: {proxy_url}")
            proxy_resp = requests.post(proxy_url, json=payload, headers=headers, timeout=10)

            if proxy_resp.ok:
                try:
                    return {"success": True, "data": proxy_resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": proxy_resp.text}}
            else:
                logger.warning(f"[Trustonic] Proxy returned status {proxy_resp.status_code}, trying lock endpoint fallback")
                fallback_proxy_url = f"{self.proxy_url}/api/v1/device/lock"
                proxy_resp = requests.post(fallback_proxy_url, json=payload, headers=headers, timeout=10)
                if proxy_resp.ok:
                    try:
                        return {"success": True, "data": proxy_resp.json()}
                    except Exception:
                        return {"success": True, "data": {"message": proxy_resp.text}}
        except Exception as px_err:
            logger.warning(f"[Trustonic] Express proxy failed/unreachable ({px_err}), falling back to direct API")

        # Fallback to direct Trustonic API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            v1_base = self.base_url.replace('/v2', '/v1') if '/v2' in self.base_url else self.base_url
            direct_url = f"{v1_base}/device/lockMessage"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Locking device directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)
            if not resp.ok:
                fallback_url = f"{v1_base}/device/lock"
                resp = requests.post(fallback_url, json=payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct device lock failed: {e}")
            return {"success": False, "error": str(e)}

    def generate_pin_unlock_v1(self, payload: dict, tenant_id: str = None) -> dict:
        """
        Generates unlock PIN for device via POST /api/v1/device/pinunlock
        """
        # Try local Express Node.js proxy first
        try:
            proxy_url = f"{self.proxy_url}/api/v1/device/pinunlock"
            headers = {"Content-Type": "application/json"}
            if tenant_id:
                headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Calling Node.js proxy for PIN unlock: {proxy_url}")
            proxy_resp = requests.post(proxy_url, json=payload, headers=headers, timeout=10)

            if proxy_resp.ok:
                try:
                    return {"success": True, "data": proxy_resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": proxy_resp.text}}
            else:
                logger.warning(f"[Trustonic] Proxy returned status {proxy_resp.status_code}, falling back to direct API")
        except Exception as px_err:
            logger.warning(f"[Trustonic] Express proxy failed/unreachable ({px_err}), falling back to direct API")

        # Fallback to direct Trustonic API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            v1_base = self.base_url.replace('/v2', '/v1') if '/v2' in self.base_url else self.base_url
            direct_url = f"{v1_base}/device/pinunlock"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Generating PIN unlock directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct PIN unlock failed: {e}")
            return {"success": False, "error": str(e)}

    def lock_device_v2(self, payload: dict, tenant_id: str = None) -> dict:
        """
        Locks device(s) via POST /api/v2/device/lock
        Payload format:
        {
           "lockList": [
              {
                 "deviceUid": "453700000000101",
                 "lockType": "lock",
                 "lockDuration": 15,
                 "lockDurationTimeUnit": "minute",
                 "lockMsgTitle": "Payment Due",
                 "lockMsgContent": "Payment is Due"
              }
           ]
        }
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        # 1. Format payload if raw list or single item passed
        if isinstance(payload, list):
            payload = {"lockList": payload}
        elif isinstance(payload, dict) and "lockList" not in payload and "deviceUid" in payload:
            payload = {
                "lockList": [
                    {
                        "deviceUid": payload.get("deviceUid"),
                        "lockType": payload.get("lockType", "lock"),
                        "lockDuration": payload.get("lockDuration"),
                        "lockDurationTimeUnit": payload.get("lockDurationTimeUnit", "minute"),
                        "lockMsgTitle": payload.get("lockMsgTitle", "Payment Due"),
                        "lockMsgContent": payload.get("lockMsgContent", "Payment is Due")
                    }
                ]
            }

        # 2. Try local Node.js proxy endpoint
        try:
            proxy_url = f"{self.proxy_url}/api/v2/device/lock"
            logger.info(f"[Trustonic] Calling proxy for V2 lock: {proxy_url}")
            resp = requests.post(proxy_url, json=payload, headers=headers, timeout=10)
            if resp.ok:
                try:
                    return {"success": True, "data": resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": resp.text}}
        except Exception as px_err:
            logger.info(f"[Trustonic] Express proxy failed ({px_err}), falling back to direct API")

        # 3. Fallback to direct Trustonic V2 API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = "https://api.cloud.trustonic.com/api/v2/device/lock"

            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Locking device V2 directly: {direct_url}")
            resp = requests.post(direct_url, json=payload, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
                if isinstance(res_data, dict) and "dataResponse" in res_data:
                    res_data = res_data["dataResponse"]
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 device lock failed: {e}")
            return {"success": False, "error": str(e)}

    def get_v2_inventory_status(self, upload_id: str, tenant_id: str = None) -> dict:
        """
        GET /api/v2/inventory?uploadId={uploadId}
        To check the status of the device upload request.
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        # 1. Try local Node.js proxy first
        try:
            proxy_url = f"{self.proxy_url}/api/v2/inventory"
            params = {"uploadId": upload_id}
            logger.info(f"[Trustonic] Calling proxy for V2 inventory status: {proxy_url} with uploadId={upload_id}")
            resp = requests.get(proxy_url, params=params, headers=headers, timeout=10)
            if resp.ok:
                try:
                    return {"success": True, "data": resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": resp.text}}
        except Exception as px_err:
            logger.info(f"[Trustonic] Express proxy failed ({px_err}), falling back to direct API")

        # 2. Fallback to direct Trustonic V2 API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = f"{self.v2_base_url}/inventory"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            params = {"uploadId": upload_id}
            logger.info(f"[Trustonic] Querying V2 inventory status directly: {direct_url} with uploadId={upload_id}")
            resp = requests.get(direct_url, params=params, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 inventory status failed: {e}")
            return {"success": False, "error": str(e)}

    def get_v2_service_status(self, service_order_id: str, page_num: int = 1, page_size: int = 1000, tenant_id: str = None) -> dict:
        """
        Query status of a service activation/deactivation request via GET /api/v2/service?serviceOrderId={serviceOrderId}.
        """
        headers = {"Content-Type": "application/json"}
        if tenant_id:
            headers["tenantId"] = tenant_id

        params = {
            "serviceOrderId": str(service_order_id),
            "pageNum": page_num if (page_num is not None and int(page_num) >= 1) else 1,
            "pageSize": page_size if page_size is not None else 1000
        }

        # 1. Try local Node.js proxy first
        try:
            proxy_url = f"{self.proxy_url}/api/v2/service"
            logger.info(f"[Trustonic] Calling proxy for V2 service status: {proxy_url} with params={params}")
            resp = requests.get(proxy_url, params=params, headers=headers, timeout=10)
            if resp.ok:
                try:
                    return {"success": True, "data": resp.json()}
                except Exception:
                    return {"success": True, "data": {"message": resp.text}}
        except Exception as px_err:
            logger.info(f"[Trustonic] Express proxy failed ({px_err}), falling back to direct API")

        # 2. Fallback to direct Trustonic V2 API
        try:
            token = self.get_token()
            if not token:
                return {"success": False, "error": "Could not acquire Trustonic authentication token"}

            direct_url = "https://api.cloud.trustonic.com/api/v2/service"
            direct_headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            if tenant_id:
                direct_headers["tenantId"] = tenant_id

            logger.info(f"[Trustonic] Querying V2 service status directly: {direct_url} with params={params}")
            resp = requests.get(direct_url, params=params, headers=direct_headers, timeout=15)

            try:
                res_data = resp.json()
            except Exception:
                res_data = {"message": resp.text}

            if resp.ok:
                return {"success": True, "data": res_data}
            else:
                return {"success": False, "error": f"Status {resp.status_code}: {res_data}", "data": res_data}

        except Exception as e:
            logger.exception(f"[Trustonic] Direct V2 service status query failed: {e}")
            return {"success": False, "error": str(e)}





