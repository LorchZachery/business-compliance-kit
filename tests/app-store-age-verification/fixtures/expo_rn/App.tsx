import { useState } from 'react';
import * as AgeRange from 'expo-age-range';

export default function App() {
  const [dob, setDob] = useState(new Date());
  async function check() {
    const range = await AgeRange.requestAgeRangeAsync({ threshold1: 18 });
    return range.lowerBound;
  }
  return null;
}
