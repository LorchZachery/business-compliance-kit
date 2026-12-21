import * as Location from 'expo-location';
import * as ImagePicker from 'expo-image-picker';
import Purchases from 'react-native-purchases';
import { supabase } from './supabase';

const API_URL = 'http://api.trailmeet.app/v1';
const SUPPORT_EMAIL = 'trailmeet.help@gmail.com';
const PRIVACY_URL = 'https://trailmeet.app/privacy';
const TERMS_URL = 'https://trailmeet.app/terms';

export async function login(phone: string) {
  return supabase.auth.signInWithOtp({ phone });
}

export async function onSignedIn(userId: string) {
  await Purchases.logIn(userId);
}

export async function saveProfile(firstName: string, dateOfBirth: string) {
  const pos = await Location.getCurrentPositionAsync({});
  const photo = await ImagePicker.launchImageLibraryAsync({});
  return supabase.from('profiles').insert({ first_name: firstName, date_of_birth: dateOfBirth, lat: pos.coords.latitude, photo });
}

export async function deleteAccount() {
  return fetch(API_URL + '/me', { method: 'DELETE' });
}

export const ABOUT = 'Lorem ipsum dolor sit amet';
