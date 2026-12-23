const gameUrl = (process.env.EXPO_PUBLIC_GAME_URL || "").trim();

module.exports = {
  expo: {
    name: "Echo Lines",
    slug: "echo-lines",
    version: "1.0.0",
    orientation: "portrait",
    scheme: "echolines",
    userInterfaceStyle: "dark",
    backgroundColor: "#000000",
    extra: {
      gameUrl,
    },
    ios: {
      supportsTablet: true,
      bundleIdentifier: "com.gameverse.echolines",
      infoPlist: {
        NSAppTransportSecurity: {
          NSAllowsArbitraryLoads: false,
        },
      },
    },
    android: {
      package: "com.gameverse.echolines",
    },
  },
};
