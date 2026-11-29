export interface Paper {
  id: string;
  title: string;
  authors: string[];
  abstract: string;
  categories: string[];
  submitted_at: string;
  updated_at: string;
  abstract_url: string;
  pdf_url: string | null;
}
export interface Collection<T> {
  items: T[];
  page: number;
  limit: number;
  has_next: boolean;
}
export interface SearchResults {
  items: Paper[];
  query: string;
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  has_previous: boolean;
  has_next: boolean;
}
export interface Activity {
  paper_id: string;
  paper: Paper;
  saved_at?: string;
  viewed_at?: string;
}
export interface Profile {
  uid: string;
  display_name: string;
  email: string | null;
  email_verified: boolean;
  created_at: string;
}
export interface Subscription {
  id: number;
  query: string;
  category: string | null;
  enabled: boolean;
  enabled_at: string;
}
export interface Notification {
  id: number;
  paper_id: string;
  paper: Paper;
  created_at: string;
  read_at: string | null;
}
export interface Inbox extends Collection<Notification> {
  unread_count: number;
}
export interface Comment {
  id: number;
  paper_id: string;
  parent_id: number | null;
  body: string | null;
  author: { display_name: string } | null;
  created_at: string;
  updated_at: string;
  deleted: boolean;
  can_edit: boolean;
  reply_count: number;
}
