import {
  StyleSheet,
  Text,
  View,
  Button,
  ActivityIndicator,
  TextInput,
  Keyboard,
  TouchableWithoutFeedback,
  ScrollView,
  TouchableOpacity,
} from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useState, useEffect } from 'react';
import { BASE_URL } from '@/constants/api';

const CUISINE_OPTIONS = [
  'Italian',
  'Chinese',
  'Mexican',
  'Japanese',
  'Thai',
  'American (New)',
  'American (Traditional)',
  'Indian',
  'Mediterranean',
  'Pizza',
  'Burgers',
  'Seafood',
  'Sushi Bars',
  'Breakfast & Brunch',
  'Cafes',
];

export default function ExploreScreen() {
  const [userId, setUserId] = useState('demo-user');
  const [zipCode, setZipCode] = useState('');
  const [cuisine, setCuisine] = useState('');
  const [zipSuggestions, setZipSuggestions] = useState<any[]>([]);
  const [cuisineSuggestions, setCuisineSuggestions] = useState<string[]>(CUISINE_OPTIONS);
  const [recommendations, setRecommendations] = useState<any[]>([]);
  const [trained, setTrained] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const insets = useSafeAreaInsets();

  const fetchRecommendations = async () => {
    const zipDigits = zipCode.replace(/[^0-9]/g, '').slice(0, 5);
    if (!zipDigits) {
      setErrorMsg('Enter a ZIP code.');
      return;
    }
    if (!userId.trim()) {
      setErrorMsg('Enter a User ID.');
      return;
    }
    setLoading(true);
    setErrorMsg('');
    setRecommendations([]);
    Keyboard.dismiss();
    try {
      const params = new URLSearchParams({
        user_id: userId.trim(),
        zip_code: zipDigits,
        limit: '10',
      });
      if (cuisine.trim()) {
        params.append('cuisine', cuisine.trim());
      }
      const url = `${BASE_URL}/recommendations?${params.toString()}`;
      const res = await fetch(url);
      if (res.status === 404) {
        const data = await res.json().catch(() => ({}));
        setErrorMsg(data.detail || 'No recommendations. Rate some restaurants on Home first.');
      } else {
        const json = await res.json();
        setTrained(Boolean(json.trained));
        setRecommendations(json.results || []);
      }
    } catch (e) {
      console.error(e);
      setErrorMsg('Connection error. Is the backend running? On a device, use your computer IP in constants/api.ts');
    } finally {
      setLoading(false);
    }
  };

  const fetchZipSuggestions = async () => {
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
  };

  const formatPrice = (p: number) =>
    p === 1 ? '$' : p === 2 ? '$$' : p === 3 ? '$$$' : '$$$$';

  useEffect(() => {
    const t = setTimeout(fetchZipSuggestions, 400);
    return () => clearTimeout(t);
  }, [zipCode]);

  useEffect(() => {
    const term = cuisine.trim().toLowerCase();
    if (!term) {
      setCuisineSuggestions(CUISINE_OPTIONS);
      return;
    }
    setCuisineSuggestions(
      CUISINE_OPTIONS.filter((c) => c.toLowerCase().includes(term)),
    );
  }, [cuisine]);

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
          <Text style={styles.appTitle}>Recommendations</Text>
          <Text style={styles.screenSubtitle}>Get picks for a ZIP code</Text>

        <TextInput
          style={styles.input}
          placeholder="User ID (e.g. demo-user)"
          placeholderTextColor="#999"
          value={userId}
          onChangeText={setUserId}
        />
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
                      {item.city
                        ? `· ${item.city}${item.state ? ', ' + item.state : ''}`
                        : ''}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            )}
          </View>
          <View style={styles.cuisineContainer}>
            <TextInput
              style={styles.input}
              placeholder="Cuisine (optional)"
              placeholderTextColor="#999"
              value={cuisine}
              onChangeText={setCuisine}
            />
            {cuisineSuggestions.length > 0 && (
              <View style={styles.zipDropdown}>
                {cuisineSuggestions.map((name) => (
                  <TouchableOpacity
                    key={name}
                    style={styles.zipOption}
                    onPress={() => {
                      setCuisine(name);
                    }}
                  >
                    <Text style={styles.zipOptionText}>{name}</Text>
                  </TouchableOpacity>
                ))}
              </View>
            )}
          </View>

          {errorMsg ? <Text style={styles.errorText}>{errorMsg}</Text> : null}

          <View style={styles.buttonContainer}>
            <Button title="Get recommendations" onPress={fetchRecommendations} color="#fff" />
          </View>

          {loading ? (
            <ActivityIndicator size="large" color="#fff" style={{ marginVertical: 24 }} />
          ) : null}

          <View style={styles.card}>
            {recommendations.length === 0 && !loading ? (
              <Text style={styles.placeholderText}>
                Enter User ID and ZIP, then tap Get recommendations.
              </Text>
            ) : (
              <>
                {trained ? (
                  <Text style={styles.trainedText}>Personalized model: trained</Text>
                ) : (
                  <Text style={styles.trainedText}>Personalized model: not trained yet</Text>
                )}
                {(() => {
                  const topFive = recommendations.slice(0, 5);
                  const bottomFive =
                    recommendations.length > 5
                      ? recommendations.slice(-5)
                      : [];
                  return (
                    <>
                      {topFive.length > 0 && (
                        <>
                          <Text style={styles.sectionHeader}>Top 5 matches</Text>
                          {topFive.map((item) => (
                            <View key={item.business_id + '-top'} style={styles.recItem}>
                              <Text style={styles.restName}>{item.name}</Text>
                              <Text style={styles.restInfo}>
                                {item.stars} Stars · {item.review_count} reviews · {formatPrice(item.price ?? -1)}
                              </Text>
                              {item.categories ? (
                                <Text style={styles.cuisineText}>{item.categories}</Text>
                              ) : null}
                              <Text style={styles.predText}>
                                Predicted for you: {typeof item.predicted_rating === 'number' ? item.predicted_rating.toFixed(1) : item.predicted_rating}★
                              </Text>
                              {item.postal_code ? (
                                <Text style={styles.zipText}>Zip: {item.postal_code}</Text>
                              ) : null}
                            </View>
                          ))}
                        </>
                      )}
                      {bottomFive.length > 0 && (
                        <>
                          <Text style={styles.sectionHeader}>Lowest 5 matches</Text>
                          {bottomFive.map((item) => (
                            <View key={item.business_id + '-low'} style={styles.recItem}>
                              <Text style={styles.restName}>{item.name}</Text>
                              <Text style={styles.restInfo}>
                                {item.stars} Stars · {item.review_count} reviews · {formatPrice(item.price ?? -1)}
                              </Text>
                              {item.categories ? (
                                <Text style={styles.cuisineText}>{item.categories}</Text>
                              ) : null}
                              <Text style={styles.predText}>
                                Predicted for you: {typeof item.predicted_rating === 'number' ? item.predicted_rating.toFixed(1) : item.predicted_rating}★
                              </Text>
                              {item.postal_code ? (
                                <Text style={styles.zipText}>Zip: {item.postal_code}</Text>
                              ) : null}
                            </View>
                          ))}
                        </>
                      )}
                    </>
                  );
                })()}
              </>
            )}
          </View>
        </ScrollView>
      </TouchableWithoutFeedback>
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
  input: {
    backgroundColor: '#fff',
    width: '100%',
    maxWidth: 340,
    padding: 14,
    borderRadius: 10,
    fontSize: 16,
    marginBottom: 12,
  },
  zipContainer: {
    width: '100%',
    maxWidth: 340,
    marginBottom: 12,
  },
  cuisineContainer: {
    width: '100%',
    maxWidth: 340,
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
  buttonContainer: {
    width: '100%',
    maxWidth: 340,
    backgroundColor: '#d32323',
    borderRadius: 10,
    overflow: 'hidden',
    marginTop: 8,
  },
  card: {
    backgroundColor: '#fff',
    width: '100%',
    maxWidth: 360,
    padding: 20,
    borderRadius: 16,
    marginTop: 20,
    minHeight: 120,
  },
  recItem: {
    marginBottom: 20,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#eee',
    paddingBottom: 12,
  },
  restName: { fontSize: 18, fontWeight: '600', color: '#333', marginBottom: 4 },
  restInfo: { fontSize: 14, color: '#666', marginBottom: 2 },
  predText: { fontSize: 14, color: '#d32323', fontWeight: '600', marginTop: 4 },
  zipText: { fontSize: 12, color: '#999', marginTop: 2 },
  sectionHeader: {
    fontSize: 16,
    fontWeight: '600',
    marginBottom: 8,
    marginTop: 4,
    color: '#333',
  },
  cuisineText: {
    fontSize: 13,
    color: '#444',
    marginTop: 2,
  },
  trainedText: {
    fontSize: 13,
    color: '#555',
    marginBottom: 8,
  },
  errorText: {
    color: '#ffdddd',
    fontSize: 14,
    textAlign: 'center',
    marginTop: 8,
  },
  placeholderText: {
    color: '#999',
    fontSize: 15,
    textAlign: 'center',
    fontStyle: 'italic',
  },
});
