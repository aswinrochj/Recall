// Shapes returned by the FastAPI server (see api/app/routers/*).

export type Season = "apr_may" | "nov_dec";
export type Chance = "high" | "medium" | "low";

export type User = { id: number; email: string; name: string; role: "student" | "admin" };
export type AuthConfig = {
  google_enabled: boolean;
  dev_login_enabled: boolean;
  email_domain: string;
};

export type Unit = { id: number; number: number; name: string };
export type Subject = {
  id: number;
  code: string;
  name: string;
  regulation: number;
  semester: number;
  units: Unit[];
  papers_done: number;
};

export type ExamRef = { year: number; season: Season };
export type HistoryDot = ExamRef & { asked: boolean; marks: number };
export type Reason = { text: string; direction: "up" | "down" | "neutral" | ""; group: string };

export type TopicPrediction = {
  topic_id: number;
  label: string;
  probability: number;
  chance: Chance;
  unit_number: number | null;
  unit_name: string | null;
  typical_marks: number | null;
  asked_count: number;
  exams_count: number;
  last_asked: ExamRef | null;
  history: HistoryDot[];
  reasons: Reason[];
};

export type UnitPrediction = {
  unit_id: number;
  number: number;
  name: string;
  expected_share: number | null;
  history: (ExamRef & { share: number })[];
};

export type ModelInfo = {
  version: string;
  method: string;
  method_label: string;
  topic_level_reliable: boolean;
  reason: string;
  trained_at: string;
};

export type SubjectPredictions = {
  subject_id: number;
  code: string;
  name: string;
  target: ExamRef | null;
  model: ModelInfo | null;
  note: string;
  exams: ExamRef[];
  topics: TopicPrediction[];
  units: UnitPrediction[];
};

export type TopPrediction = {
  subject_id: number;
  code: string;
  topic_id: number;
  label: string;
  probability: number;
  chance: Chance;
  reliable: boolean;
};

export type TopicQuestion = {
  id: number;
  text: string;
  part: string;
  label: string;
  marks: number;
  unit_id: number | null;
  exam_year: number;
  exam_season: Season;
};
export type TopicDetail = {
  id: number;
  subject_id: number;
  label: string;
  is_manual: boolean;
  question_count: number;
  questions: TopicQuestion[];
};
export type TopicInsight = {
  topic_id: number;
  subject_id: number;
  label: string;
  target: ExamRef | null;
  probability: number | null;
  chance: Chance | null;
  reasons: Reason[];
  history: HistoryDot[];
  related: { topic_id: number; label: string; probability: number | null }[];
  note: string;
};

export type MetricBlock = {
  precision_at_10: number | null;
  recall_at_10: number | null;
  hit_rate: number | null;
  roc_auc: number | null;
  brier: number | null;
  n_exams: number;
};
export type ExamMetric = {
  model: string;
  subject_id: number;
  year: number;
  season: Season;
  precision_at_10: number | null;
  recall_at_10: number | null;
  hit_rate: number | null;
  n_candidates: number;
  n_asked: number;
};
export type ModelPerformance = {
  model: ModelInfo | null;
  note: string;
  data?: {
    n_subjects: number;
    n_sessions: number;
    n_questions: number;
    n_topics: number;
    n_rows: number;
    positive_rate: number | null;
  };
  k?: number;
  n_exams?: number;
  overall?: Record<string, MetricBlock>;
  per_subject?: Record<string, Record<string, MetricBlock>>;
  per_exam?: ExamMetric[];
  units?: {
    overall: Record<string, { mae: number; n_exams: number }>;
    chosen: string;
  };
  subject_codes?: Record<string, string>;
  labels?: Record<string, string>;
};

export type PaperStatus = "queued" | "processing" | "needs_review" | "done" | "failed";
export type Paper = {
  id: number;
  subject_id: number;
  subject_code: string;
  exam_year: number;
  exam_season: Season;
  status: PaperStatus;
  attempts: number;
  error: string | null;
  page_count: number | null;
  ocr_seconds: number | null;
  original_filename: string;
  created_at: string;
};
export type PaperQuestion = {
  id?: number;
  part: "A" | "B" | "C";
  label: string;
  marks: number;
  unit_id: number | null;
  text: string;
  ocr_confidence?: number | null;
  needs_check?: boolean;
};
export type PaperDetail = Paper & {
  pages: { page_number: number; image_url: string; ocr_confidence: number | null }[];
  questions: PaperQuestion[];
};

export type SearchResult = {
  query: string;
  total: number;
  groups: {
    topic_id: number | null;
    topic_label: string | null;
    subject_id: number;
    subject_code: string;
    questions: {
      id: number;
      text: string;
      part: string;
      label: string;
      marks: number;
      unit_number: number | null;
      exam_year: number;
      exam_season: Season;
    }[];
  }[];
};

export type Report = {
  id: number;
  question_id: number | null;
  paper_id: number | null;
  reason: string;
  status: "open" | "resolved" | "dismissed";
  created_at: string;
  reporter_email: string | null;
  question_text: string | null;
};

export type Stats = {
  papers: number;
  questions: number;
  subjects: number;
  units: number;
  backtest_hit_rate: number | null;
};
