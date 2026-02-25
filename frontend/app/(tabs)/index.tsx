import {
  StyleSheet,
  Text,
  View,
  ActivityIndicator,
  TextInput,
  Keyboard,
  TouchableWithoutFeedback,
  TouchableOpacity,
  ScrollView,
  Modal,
  Animated,
} from 'react-native';
import { MaterialIcons } from '@expo/vector-icons';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useState, useEffect, useCallback, useRef } from 'react';
import { Alert } from 'react-native';
import { BASE_URL } from '@/constants/api';

const DEBOUNCE_MS = 400;

export default function HomeScreen() {
  const [userId, setUserId] = useState('');
  const [zipCode, setZipCode] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [zipSuggestions, setZipSuggestions] = useState<any[]>([]);
  const [ratingBusyId, setRatingBusyId] = useState<string | null>(null);
  const [ratedMap, setRatedMap] = useState<Record<string, number>>({});
  const [ratedCount, setRatedCount] = useState(0);
  const [hasTrained, setHasTrained] = useState(false);
  const [userIdSuggestions, setUserIdSuggestions] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [trainModalVisible, setTrainModalVisible] = useState(false);
  const trainProgress = useRef(new Animated.Value(0)).current;
  const insets = useSafeAreaInsets();

  const fetchSearch = useCallback(async () => {
    const zipDigits = zipCode.replace(/[^0-9]/g, '').slice(0, 5);
    if (!zipDigits) {
      setSearchResults([]);
      return;
    }
    setLoading(true);
    setErrorMsg('');
    try {
      const params = new URLSearchParams({
          zip_code: zipDigits,
        limit: '25',
      });
      if (searchQuery.trim()) params.append('query', searchQuery.trim());
      const res = await fetch(`${BASE_URL}/restaurants/search?${params.toString()}`);
      if (res.status === 404) {
        setSearchResults([]);
      } else {
        const json = await res.json();
        setSearchResults(json);
      }
    } catch (e) {
      console.error(e);
      setErrorMsg('Connection error. Is the backend running? Use your computer IP for device.');
      setSearchResults([]);
    } finally {
      setLoading(false);
    }
  }, [zipCode, searchQuery]);

  const fetchZipSuggestions = useCallback(async () => {
    const prefix = zipCode.replace(/[^0-9]/g, '').slice(0, 5);
    if (!prefix || prefix.length < 2) {
      setZipSuggestions([]);
      return;
    }
    try {
      const params = new URLSearchParams({ prefix, limit: '8' });
      const res = await fetch(`${BASE_URL}/zip_suggestions?${params.toString()}`);
      if (res.status === 404) {
        setZipSuggestions([]);
      } else {
        const json = await res.json();
        setZipSuggestions(json);
      }
    } catch {
      setZipSuggestions([]);
    }
  }, [zipCode]);

  // Load suggestions for existing user IDs
  useEffect(() => {
    const term = userId.trim();
    if (!term) {
      setUserIdSuggestions([]);
      return;
    }
    const t = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ prefix: term, limit: '8' });
        const res = await fetch(`${BASE_URL}/users/suggest?${params.toString()}`);
        if (res.ok) {
          const json = await res.json();
          setUserIdSuggestions(Array.isArray(json) ? json : []);
        } else {
          setUserIdSuggestions([]);
        }
      } catch {
        setUserIdSuggestions([]);
      }
    }, 300);
    return () => clearTimeout(t);
  }, [userId]);

  // Load existing ratings when user changes
  useEffect(() => {
    const id = userId.trim();
    if (!id) {
      setRatedMap({});
      setRatedCount(0);
      setHasTrained(false);
      return;
    }
    (async () => {
      try {
        const res = await fetch(`${BASE_URL}/ratings?user_id=${encodeURIComponent(id)}`);
        if (res.ok) {
          const json = await res.json();
          if (Array.isArray(json)) {
            const map: Record<string, number> = {};
            json.forEach((r: any) => {
              if (r.business_id) map[r.business_id] = r.rating;
            });
            setRatedMap(map);
            setRatedCount(json.length);
          }
        } else {
          setRatedMap({});
          setRatedCount(0);
        }
      } catch {
        setRatedMap({});
        setRatedCount(0);
      }
      setHasTrained(false);
    })();
  }, [userId]);

  useEffect(() => {
    const t = setTimeout(fetchSearch, DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [zipCode, searchQuery, fetchSearch]);

  useEffect(() => {
    const t = setTimeout(fetchZipSuggestions, DEBOUNCE_MS);
    return () => clearTimeout(t);
  }, [zipCode, fetchZipSuggestions]);

  const rateRestaurant = async (businessId: string, rating: number) => {
    if (!userId.trim()) {
      setErrorMsg('Enter a User ID first.');
      return;
    }
    setRatingBusyId(businessId);
    setErrorMsg('');
    try {
      const res = await fetch(`${BASE_URL}/rate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, business_id: businessId, rating }),
      });
      if (!res.ok) {
        setErrorMsg('Failed to save rating.');
      } else {
        setRatedMap((prev) => ({ ...prev, [businessId]: rating }));
        setRatedCount((c) => c + 1);
      }
    } catch (e) {
      setErrorMsg('Connection error while rating.');
    } finally {
      setRatingBusyId(null);
    }
  };

  const formatPrice = (p: number) =>
    p === 1 ? '$' : p === 2 ? '$$' : p === 3 ? '$$$' : '$$$$';

  return (
    <SafeAreaView style={styles.safeArea}>
      <TouchableWithoutFeedback onPress={Keyboard.dismiss}>
        <ScrollView
          style={styles.scroll}
          contentContainerStyle={[
            styles.container,
            { paddingTop: insets.top + 12 },
          ]}
          keyboardShouldPersistTaps="handled"
        >
          <Text style={styles.appTitle}>Zip n Dine</Text>
          <Text style={styles.screenSubtitle}>Rate restaurants you know</Text>

        <View style={styles.userContainer}>
          <TextInput
            style={styles.input}
            placeholder="User ID (e.g. demo-user)"
            placeholderTextColor="#999"
            value={userId}
            onChangeText={(text) => {
              setUserId(text);
              setUserIdSuggestions([]);
            }}
          />
          {userIdSuggestions.length > 0 && (
            <View style={styles.userDropdown}>
              {userIdSuggestions.map((id) => (
                <TouchableOpacity
                  key={id}
                  style={styles.userOption}
                  onPress={() => {
                    setUserId(id);
                    setUserIdSuggestions([]);
                  }}
                >
                  <Text style={styles.userOptionText}>{id}</Text>
                </TouchableOpacity>
              ))}
              {userId.trim().length > 0 &&
                !userIdSuggestions.includes(userId.trim()) && (
                  <TouchableOpacity
                    style={styles.userOption}
                    onPress={async () => {
                      const newId = userId.trim();
                      try {
                        await fetch(
                          `${BASE_URL}/users/create?user_id=${encodeURIComponent(
                            newId,
                          )}`,
                          { method: 'POST' },
                        );
                      } catch {
                        // ignore; profile creation is best-effort
                      }
                      setUserId(newId);
                      setUserIdSuggestions([]);
                    }}
                  >
                    <Text style={styles.userOptionText}>
                      Create new id “{userId.trim()}”
                    </Text>
                  </TouchableOpacity>
                )}
            </View>
          )}
        </View>
        <View style={styles.zipContainer}>
          <TextInput
            style={styles.input}
            placeholder="ZIP code (e.g. 93101)"
            placeholderTextColor="#999"
            keyboardType="numeric"
            value={zipCode}
            onChangeText={(text) => {
              setZipCode(text);
            }}
          />
          {zipSuggestions.length > 0 && (
            <View style={styles.zipDropdown}>
              {zipSuggestions.map((item) => (
                <TouchableOpacity
                  key={item.postal_code}
                  style={styles.zipOption}
                  onPress={() => {
                    const label = item.city
                      ? `${item.postal_code} · ${item.city}${
                          item.state ? ', ' + item.state : ''
                        }`
                      : item.postal_code;
                    setZipCode(label);
                    setZipSuggestions([]);
                  }}
                >
                  <Text style={styles.zipOptionText}>
                    {item.postal_code}{' '}
                    {item.city ? `· ${item.city}${item.state ? ', ' + item.state : ''}` : ''}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
          )}
        </View>
        <View
          style={[
            styles.trainButtonContainer,
            ratedCount < 3 && styles.trainButtonDisabled,
          ]}
        >
          <TouchableOpacity
            activeOpacity={0.8}
            onPress={async () => {
              if (ratedCount < 3) {
                Alert.alert(
                  'Not enough ratings',
                  'Rate at least 3 restaurants before training.',
                );
                return;
              }
              const id = userId.trim();
              if (!id) {
                Alert.alert('Missing user', 'Enter a User ID before training.');
                return;
              }
              setTrainModalVisible(true);
              trainProgress.setValue(0);
              Animated.timing(trainProgress, {
                toValue: 1,
                duration: 2000,
                useNativeDriver: false,
              }).start();
              try {
                await fetch(
                  `${BASE_URL}/retrain?user_id=${encodeURIComponent(id)}`,
                  { method: 'POST' },
                );
                setHasTrained(true);
                Alert.alert(
                  'Training complete',
                  'Your recommendations have been updated based on your ratings.',
                );
              } catch {
                Alert.alert(
                  'Training failed',
                  'Something went wrong retraining the model. Please try again later.',
                );
              } finally {
                setTrainModalVisible(false);
              }
            }}
          >
            <Text style={styles.trainButtonText}>
              {hasTrained ? 'Retrain recommendations' : 'Train recommendations'}
            </Text>
          </TouchableOpacity>
        </View>
        <TextInput
          style={styles.input}
          placeholder="Search restaurant by name..."
          placeholderTextColor="#999"
          value={searchQuery}
          onChangeText={setSearchQuery}
        />

          {errorMsg ? <Text style={styles.errorText}>{errorMsg}</Text> : null}
          {loading ? (
            <ActivityIndicator size="small" color="#fff" style={{ marginVertical: 8 }} />
          ) : null}

          <View style={styles.card}>
            {searchResults.length === 0 && zipCode.trim() && !loading ? (
              <Text style={styles.placeholderText}>
                No restaurants in this ZIP. Try another or type a name.
              </Text>
            ) : !zipCode.trim() ? (
              <Text style={styles.placeholderText}>Enter a ZIP code to see restaurants.</Text>
            ) : (
              <>
                {searchResults.map((item) => (
                  <View key={item.business_id} style={styles.recItem}>
                    <Text style={styles.restName}>{item.name}</Text>
                    <Text style={styles.restInfo}>
                      {item.stars} Stars · {item.review_count} reviews · {formatPrice(item.price ?? -1)}
                    </Text>
                    {item.postal_code ? (
                      <Text style={styles.zipText}>Zip: {item.postal_code}</Text>
                    ) : null}
                    <View style={styles.ratingRow}>
                      {[1, 2, 3, 4, 5].map((score) => {
                        const isSelected = ratedMap[item.business_id] >= score;
                        return (
                          <TouchableOpacity
                            key={score}
                            disabled={ratingBusyId === item.business_id}
                            onPress={() => rateRestaurant(item.business_id, score)}
                          >
                            <MaterialIcons
                              name={isSelected ? 'star' : 'star-border'}
                              size={26}
                              color={isSelected ? '#f1c40f' : '#ccc'}
                              style={styles.starIcon}
                            />
                          </TouchableOpacity>
                        );
                      })}
                    </View>
                  </View>
                ))}
              </>
            )}
          </View>
        </ScrollView>
      </TouchableWithoutFeedback>
      <Modal visible={trainModalVisible} transparent animationType="fade">
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.progressCircle}>
              <Animated.View
                style={[
                  styles.progressInner,
                  {
                    transform: [
                      {
                        scale: trainProgress.interpolate({
                          inputRange: [0, 1],
                          outputRange: [0.3, 1],
                        }),
                      },
                    ],
                    opacity: trainProgress.interpolate({
                      inputRange: [0, 1],
                      outputRange: [0.6, 1],
                    }),
                  },
                ]}
              />
            </View>
            <Text style={styles.modalText}>Training recommendations...</Text>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: '#E5E5E5' },
  scroll: { flex: 1, backgroundColor: '#E5E5E5' },
  container: {
    padding: 20,
    paddingBottom: 40,
    alignItems: 'center',
  },
  appTitle: {
    fontSize: 34,
    fontWeight: 'bold',
    color: '#d32323',
    marginBottom: 8,
  },
  screenSubtitle: {
    fontSize: 16,
    color: '#555',
    marginBottom: 20,
  },
  userContainer: {
    width: '100%',
    maxWidth: 340,
    marginBottom: 12,
  },
  zipContainer: {
    width: '100%',
    maxWidth: 340,
    marginBottom: 12,
  },
  input: {
    backgroundColor: '#fff',
    width: '100%',
    maxWidth: 340,
    padding: 14,
    borderRadius: 10,
    fontSize: 16,
    marginBottom: 12,
  },
  zipDropdown: {
    backgroundColor: '#fff',
    borderRadius: 8,
    marginTop: 4,
    maxHeight: 160,
    overflow: 'hidden',
  },
  zipOption: {
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#eee',
  },
  zipOptionText: {
    fontSize: 14,
    color: '#333',
  },
  userDropdown: {
    backgroundColor: '#fff',
    borderRadius: 8,
    marginTop: 4,
    maxHeight: 160,
    overflow: 'hidden',
  },
  userOption: {
    paddingVertical: 8,
    paddingHorizontal: 10,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#eee',
  },
  userOptionText: {
    fontSize: 14,
    color: '#333',
  },
  trainButtonContainer: {
    width: '100%',
    maxWidth: 340,
    backgroundColor: '#d32323',
    borderRadius: 10,
    paddingVertical: 10,
    marginBottom: 12,
    alignSelf: 'center',
  },
  trainButtonDisabled: {
    opacity: 0.5,
  },
  trainButtonText: {
    color: '#fff',
    fontWeight: '600',
    fontSize: 16,
    textAlign: 'center',
  },
  card: {
    backgroundColor: '#fff',
    width: '100%',
    maxWidth: 360,
    padding: 20,
    borderRadius: 16,
    marginTop: 8,
    minHeight: 120,
  },
  recItem: {
    marginBottom: 20,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#eee',
    paddingBottom: 12,
  },
  restName: {
    fontSize: 18,
    fontWeight: '600',
    color: '#333',
    marginBottom: 4,
  },
  restInfo: { fontSize: 14, color: '#666', marginBottom: 2 },
  zipText: { fontSize: 12, color: '#999', marginTop: 2 },
  ratingRow: {
    flexDirection: 'row',
    marginTop: 8,
    justifyContent: 'flex-start',
    gap: 8,
  },
  starIcon: {
    marginHorizontal: 2,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.4)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  modalCard: {
    backgroundColor: '#fff',
    padding: 24,
    borderRadius: 16,
    alignItems: 'center',
    width: 220,
  },
  progressCircle: {
    width: 80,
    height: 80,
    borderRadius: 40,
    borderWidth: 6,
    borderColor: '#d32323',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 16,
  },
  progressInner: {
    width: 60,
    height: 60,
    borderRadius: 30,
    backgroundColor: '#f8d7da',
  },
  modalText: {
    fontSize: 15,
    fontWeight: '500',
    color: '#333',
    textAlign: 'center',
  },
  errorText: {
    color: '#ffdddd',
    fontSize: 14,
    textAlign: 'center',
    marginBottom: 8,
  },
  placeholderText: {
    color: '#999',
    fontSize: 15,
    textAlign: 'center',
    fontStyle: 'italic',
  },
});
