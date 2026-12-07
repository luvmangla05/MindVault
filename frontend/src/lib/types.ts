export type Doc = {
  id: string;
  title: string;
  kind: string;
  collection: string;
  segment_count: number;
  created_at: string;
  body?: string;
  segments?: { text: string; location: string }[];
};
export type Source = {
  id: number;
  title?: string;
  text: string;
  location: string;
};
export type Result = {
  artifactId?: string;
  answer?: string;
  citations?: number[];
  sources?: Source[];
  questions?: {
    question: string;
    choices: string[];
    answer: number;
    explanation: string;
  }[];
};
