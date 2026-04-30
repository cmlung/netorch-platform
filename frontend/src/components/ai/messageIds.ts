let fallbackSequence = 0;

export function createChatMessageId(prefix: string): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }

  fallbackSequence += 1;
  return `${prefix}-${Date.now()}-${fallbackSequence}`;
}

export function resetChatMessageIdSequenceForTests() {
  fallbackSequence = 0;
}
