import * as SecureStore from 'expo-secure-store';

/**
 * Small key-value store. The auth token lives in the device keychain/keystore
 * via expo-secure-store (spec A2: "stores the token securely").
 */
export const storage = {
  async get(key: string): Promise<string | null> {
    try {
      return await SecureStore.getItemAsync(key);
    } catch {
      return null;
    }
  },
  async set(key: string, value: string): Promise<void> {
    try {
      await SecureStore.setItemAsync(key, value);
    } catch {
      // Ignore: the app still works for this session.
    }
  },
  async remove(key: string): Promise<void> {
    try {
      await SecureStore.deleteItemAsync(key);
    } catch {
      // ignore
    }
  },
};

export const KEYS = {
  token: 'irl.token',
  user: 'irl.user',
  locationAsked: 'irl.locationAsked',
};
