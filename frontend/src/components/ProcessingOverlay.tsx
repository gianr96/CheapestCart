import React, { useEffect, useRef } from 'react';
import { View, Text, StyleSheet, Animated, Easing, Dimensions } from 'react-native';
import { BlurView } from 'expo-blur';
import { theme } from '@/src/theme';

const MESSAGES = [
  'Querying supermarkets...',
  'Normalizing data via Fuzzy Matching...',
  'Calculating Winner Logic...',
  'Finalizing your cheapest cart...',
];

const { width } = Dimensions.get('window');

export default function ProcessingOverlay({ visible }: { visible: boolean }) {
  const rotate = useRef(new Animated.Value(0)).current;
  const pulse = useRef(new Animated.Value(0)).current;
  const messageOpacity = useRef(new Animated.Value(1)).current;
  const [index, setIndex] = React.useState(0);

  useEffect(() => {
    if (!visible) return;
    // Rotation loop
    const rotateLoop = Animated.loop(
      Animated.timing(rotate, {
        toValue: 1,
        duration: 2400,
        easing: Easing.linear,
        useNativeDriver: true,
      }),
    );
    // Pulse loop
    const pulseLoop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { toValue: 1, duration: 1200, easing: Easing.out(Easing.quad), useNativeDriver: true }),
        Animated.timing(pulse, { toValue: 0, duration: 1200, easing: Easing.in(Easing.quad), useNativeDriver: true }),
      ]),
    );
    rotateLoop.start();
    pulseLoop.start();
    return () => {
      rotateLoop.stop();
      pulseLoop.stop();
    };
  }, [visible, rotate, pulse]);

  useEffect(() => {
    if (!visible) {
      setIndex(0);
      return;
    }
    const iv = setInterval(() => {
      Animated.sequence([
        Animated.timing(messageOpacity, { toValue: 0, duration: 200, useNativeDriver: true }),
        Animated.timing(messageOpacity, { toValue: 1, duration: 260, useNativeDriver: true }),
      ]).start();
      setIndex((i) => (i + 1) % MESSAGES.length);
    }, 1400);
    return () => clearInterval(iv);
  }, [visible, messageOpacity]);

  const spin = rotate.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] });
  const spinReverse = rotate.interpolate({ inputRange: [0, 1], outputRange: ['360deg', '0deg'] });
  const scale = pulse.interpolate({ inputRange: [0, 1], outputRange: [1, 1.15] });
  const dotOpacity = pulse.interpolate({ inputRange: [0, 1], outputRange: [0.4, 1] });

  if (!visible) return null;

  return (
    <View style={StyleSheet.absoluteFill} testID="processing-overlay" pointerEvents="auto">
      <BlurView intensity={80} tint="dark" style={StyleSheet.absoluteFill} />
      <View style={styles.tint} />
      <View style={styles.center}>
        {/* Radar rings */}
        <View style={styles.radarBox}>
          <Animated.View style={[styles.ringOuter, { transform: [{ rotate: spin }] }]} />
          <Animated.View style={[styles.ringMid, { transform: [{ rotate: spinReverse }] }]} />
          <Animated.View style={[styles.dot, { transform: [{ scale }], opacity: dotOpacity }]} />
          <View style={styles.core} />
          <View style={styles.crossH} />
          <View style={styles.crossV} />
        </View>

        <Text style={styles.title} testID="processing-title">SCANNING PRICES</Text>

        <Animated.Text style={[styles.message, { opacity: messageOpacity }]} testID="processing-message">
          {MESSAGES[index]}
        </Animated.Text>

        <View style={styles.progressTrack}>
          <Animated.View
            style={[
              styles.progressFill,
              {
                width: pulse.interpolate({ inputRange: [0, 1], outputRange: ['20%', '95%'] }),
              },
            ]}
          />
        </View>
      </View>
    </View>
  );
}

const RING = 220;

const styles = StyleSheet.create({
  tint: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: 'rgba(11,15,25,0.65)',
  },
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: theme.space.xl,
  },
  radarBox: {
    width: RING, height: RING,
    alignItems: 'center', justifyContent: 'center',
    marginBottom: theme.space.xl,
  },
  ringOuter: {
    position: 'absolute',
    width: RING, height: RING,
    borderRadius: RING / 2,
    borderWidth: 2,
    borderColor: 'rgba(0,230,118,0.28)',
    borderTopColor: theme.color.brand,
  },
  ringMid: {
    position: 'absolute',
    width: RING * 0.72, height: RING * 0.72,
    borderRadius: (RING * 0.72) / 2,
    borderWidth: 2,
    borderColor: 'rgba(0,230,118,0.15)',
    borderRightColor: theme.color.brand,
  },
  dot: {
    position: 'absolute',
    width: 14, height: 14, borderRadius: 7,
    backgroundColor: theme.color.brand,
    shadowColor: theme.color.brand,
    shadowOpacity: 0.9,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 0 },
    elevation: 8,
  },
  core: {
    width: 6, height: 6, borderRadius: 3,
    backgroundColor: theme.color.brand,
  },
  crossH: {
    position: 'absolute',
    width: RING * 0.6, height: 1,
    backgroundColor: 'rgba(0,230,118,0.18)',
  },
  crossV: {
    position: 'absolute',
    height: RING * 0.6, width: 1,
    backgroundColor: 'rgba(0,230,118,0.18)',
  },
  title: {
    color: theme.color.brand,
    fontSize: 12,
    letterSpacing: 3,
    fontWeight: '700',
    marginBottom: theme.space.md,
  },
  message: {
    color: theme.color.onSurface,
    fontSize: 16,
    fontWeight: '500',
    textAlign: 'center',
    minHeight: 24,
  },
  progressTrack: {
    marginTop: theme.space.xl,
    height: 3,
    width: Math.min(width - 80, 320),
    backgroundColor: 'rgba(255,255,255,0.08)',
    borderRadius: 2,
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    backgroundColor: theme.color.brand,
    borderRadius: 2,
  },
});
