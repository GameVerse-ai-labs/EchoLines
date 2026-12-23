import { StatusBar } from "expo-status-bar";
import { StyleSheet, Text, View } from "react-native";
import { WebView } from "react-native-webview";

const gameUrl = (process.env.EXPO_PUBLIC_GAME_URL || "").trim();

export default function App() {
  if (!gameUrl) {
    return (
      <View style={styles.center}>
        <StatusBar style="light" />
        <Text style={styles.title}>ECHO LINES</Text>
        <Text style={styles.copy}>
          Set EXPO_PUBLIC_GAME_URL to the shared game URL, then restart Expo.
        </Text>
      </View>
    );
  }

  return (
    <View style={styles.root}>
      <StatusBar style="light" />
      <WebView
        source={{ uri: gameUrl }}
        style={styles.web}
        originWhitelist={["*"]}
        javaScriptEnabled
        domStorageEnabled
        allowsInlineMediaPlayback
        mediaPlaybackRequiresUserAction={false}
        setSupportMultipleWindows={false}
        startInLoadingState
        renderError={() => (
          <View style={styles.center}>
            <Text style={styles.copy}>Could not load the game at {gameUrl}</Text>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: "#000000",
  },
  web: {
    flex: 1,
    backgroundColor: "#000000",
  },
  center: {
    flex: 1,
    backgroundColor: "#000000",
    alignItems: "center",
    justifyContent: "center",
    padding: 24,
  },
  title: {
    color: "#88ffff",
    fontSize: 28,
    letterSpacing: 6,
    marginBottom: 12,
  },
  copy: {
    color: "#a0dcff",
    fontSize: 15,
    textAlign: "center",
  },
});
