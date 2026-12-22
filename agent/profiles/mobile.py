"""Android, iOS, React Native and Flutter roles."""

ALL_KEYWORDS: list[str] = [
    "Android Developer",
    "React Native Developer",
    "Mobile Developer",
    "iOS Developer",
    "Flutter Developer",
    "Mobile Engineer",
    "Android Engineer",
    "React Native Engineer",
    "Mobile App Developer",
    "Kotlin Developer",
    "Swift Developer",
    "Cross Platform Developer",
]

TRACK_B_SIGNALS: list[str] = [
    "react native", "flutter", "cross platform", "cross-platform",
    "xamarin", "ionic", "capacitor", "expo", "nativescript",
]

REQUIRED_TECH_SIGNALS: frozenset[str] = frozenset([
    "mobile",
    "android",
    "ios",
    " swift ",
    "kotlin",
    "react native",
    "flutter",
    "mobile developer",
    "mobile engineer",
    "android developer",
    "android engineer",
    "ios developer",
    "ios engineer",
    "react native developer",
    "react native engineer",
    "flutter developer",
    "flutter engineer",
    "cross platform",
    "cross-platform",
    "mobile app",
])

TARGET_A_ROLES: list[str] = [
    "android developer", "android engineer",
    "ios developer", "ios engineer",
    "mobile developer", "mobile engineer",
    "mobile app developer", "mobile app engineer",
    "kotlin developer", "swift developer",
]

TARGET_B_ROLES: list[str] = [
    "react native developer", "react native engineer",
    "flutter developer", "flutter engineer",
    "cross platform developer", "cross platform engineer",
    "cross-platform developer", "cross-platform engineer",
]

STACK_KEYWORDS: list[str] = [
    "kotlin", "swift", "java", "objective-c",
    "react native", "flutter", "dart",
    "android sdk", "ios sdk", "xcode", "android studio",
    "jetpack", "jetpack compose", "swiftui", "uikit",
    "firebase", "rest api", "graphql",
    "mvvm", "mvp", "clean architecture",
    "ci/cd", "fastlane", "gradle", "cocoapods",
    "play store", "app store", "push notifications",
]

EXPANSIONS: dict[str, list[str]] = {
    "android developer":         ["Android Engineer", "Android Software Engineer", "Kotlin Developer"],
    "react native developer":    ["React Native Engineer", "React Native Mobile Developer", "RN Developer"],
    "mobile developer":          ["Mobile Engineer", "Mobile App Developer", "Mobile Software Engineer"],
    "ios developer":             ["iOS Engineer", "Swift Developer", "iOS Software Engineer"],
    "flutter developer":         ["Flutter Engineer", "Dart Developer", "Cross Platform Mobile Developer"],
    "mobile engineer":           ["Mobile Developer", "Mobile Application Engineer", "App Developer"],
    "android engineer":          ["Android Developer", "Android Application Developer", "Kotlin Engineer"],
    "react native engineer":     ["React Native Developer", "React Native App Developer"],
    "mobile app developer":      ["Mobile Application Developer", "App Developer", "Mobile Software Developer"],
    "kotlin developer":          ["Kotlin Engineer", "Android Kotlin Developer", "Android Developer"],
    "swift developer":           ["Swift Engineer", "iOS Swift Developer", "iOS Developer"],
    "cross platform developer":  ["Cross Platform Engineer", "Flutter Developer", "React Native Developer"],
}

# Second headline keyword stored with each run
KEYWORD_B_INDEX = 1
