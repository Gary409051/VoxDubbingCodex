import type { SupportedLocale } from "../i18n/translations";

export interface TargetLanguageOption {
  code: string;
  label: string;
}

const TARGET_LANGUAGE_ALIASES: Record<string, string> = {
  "ar": "ar",
  "cs": "cs",
  "de": "de",
  "el": "el",
  "en": "en",
  "en-gb": "en",
  "en-us": "en",
  "es": "es",
  "fi": "fi",
  "fr": "fr",
  "hi": "hi",
  "id": "id",
  "it": "it",
  "ja": "ja",
  "ko": "ko",
  "nl": "nl",
  "pl": "pl",
  "pt": "pt",
  "ro": "ro",
  "ru": "ru",
  "th": "th",
  "tr": "tr",
  "uk": "uk",
  "vi": "vi",
  "yue": "yue",
  "zh": "zh",
  "zh-cn": "zh",
  "zh-hans": "zh",
  "zh-yue": "yue",
};

const TARGET_LANGUAGE_CATALOG: Array<{
  code: string;
  labels: Record<SupportedLocale, string>;
}> = [
  { code: "ar", labels: { en: "Arabic", "zh-Hans": "阿拉伯语" } },
  { code: "cs", labels: { en: "Czech", "zh-Hans": "捷克语" } },
  { code: "de", labels: { en: "German", "zh-Hans": "德语" } },
  { code: "el", labels: { en: "Greek", "zh-Hans": "希腊语" } },
  { code: "en", labels: { en: "English", "zh-Hans": "英语" } },
  { code: "es", labels: { en: "Spanish", "zh-Hans": "西班牙语" } },
  { code: "fi", labels: { en: "Finnish", "zh-Hans": "芬兰语" } },
  { code: "fr", labels: { en: "French", "zh-Hans": "法语" } },
  { code: "hi", labels: { en: "Hindi", "zh-Hans": "印地语" } },
  { code: "id", labels: { en: "Indonesian", "zh-Hans": "印度尼西亚语" } },
  { code: "it", labels: { en: "Italian", "zh-Hans": "意大利语" } },
  { code: "ja", labels: { en: "Japanese", "zh-Hans": "日语" } },
  { code: "ko", labels: { en: "Korean", "zh-Hans": "韩语" } },
  { code: "nl", labels: { en: "Dutch", "zh-Hans": "荷兰语" } },
  { code: "pl", labels: { en: "Polish", "zh-Hans": "波兰语" } },
  { code: "pt", labels: { en: "Portuguese", "zh-Hans": "葡萄牙语" } },
  { code: "ro", labels: { en: "Romanian", "zh-Hans": "罗马尼亚语" } },
  { code: "ru", labels: { en: "Russian", "zh-Hans": "俄语" } },
  { code: "th", labels: { en: "Thai", "zh-Hans": "泰语" } },
  { code: "tr", labels: { en: "Turkish", "zh-Hans": "土耳其语" } },
  { code: "uk", labels: { en: "Ukrainian", "zh-Hans": "乌克兰语" } },
  { code: "vi", labels: { en: "Vietnamese", "zh-Hans": "越南语" } },
  { code: "yue", labels: { en: "Cantonese", "zh-Hans": "粤语" } },
  { code: "zh", labels: { en: "Chinese (Mandarin)", "zh-Hans": "中文（普通话）" } },
];

export function getSupportedTargetLanguageOptions(locale: SupportedLocale): TargetLanguageOption[] {
  return TARGET_LANGUAGE_CATALOG.map((language) => ({
    code: language.code,
    label: language.labels[locale] ?? language.labels.en,
  }));
}

export function normalizeTargetLanguageCode(languageCode: string): string {
  const normalized = languageCode.trim().toLowerCase();
  return TARGET_LANGUAGE_ALIASES[normalized] ?? normalized;
}
