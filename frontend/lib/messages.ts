export type Contact = { id: number; label: string };

export type ConversationSummary = {
  id: number;
  subject: string;
  participants: string[];
  unread: boolean;
  last_message: { sender_name: string; excerpt: string } | null;
  last_message_at: string | null;
  archived: boolean;
  created_at: string;
};

export type ChatMessage = { id: number; sender_name: string; mine: boolean; body: string; created_at: string };

export type Conversation = ConversationSummary & { messages: ChatMessage[] };
