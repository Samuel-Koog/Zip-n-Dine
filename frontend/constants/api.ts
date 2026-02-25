import { Platform } from 'react-native';

/** Your computer's IP for physical device (same Wi‑Fi as phone). Simulator/emulator use built-in defaults. */
const HOST_IP = '192.168.5.23';

/**
 * Backend API base URL.
 * We always use HOST_IP so both simulator and physical device
 * talk to the same backend address.
 *
 * Backend: uvicorn main:app --reload --host 0.0.0.0 --port 8000
 * HOST_IP: set to the IP you used in your phone browser to reach the API.
 */
export const getBaseUrl = (): string => {
  return `http://${HOST_IP}:8000`;
};

export const BASE_URL = getBaseUrl();
