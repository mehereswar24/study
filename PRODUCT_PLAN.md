# Study AI 2.0 - Product Plan

## Product Vision
Study AI is an AI-powered learning platform that converts educational content into a structured knowledge system rather than simply functioning as a PDF chatbot. It transforms uploaded content into a reusable knowledge library using an OKF-inspired architecture.

## CORE OBJECTIVES
- Upload any educational content.
- Automatically extract and organize knowledge.
- Generate Notes, Flashcards, Quizzes, Mind Maps, and Glossaries.
- Enable contextual chatbot interactions.
- Track learner progress.
- Identify weak areas.
- Create personalized study plans.
- Support exam preparation.
- Build a reusable long-term knowledge repository.

## SYSTEM MODULES
1. **Authentication Service**: Login, Registration, Roles, Premium.
2. **Content Ingestion Engine**: PDF, DOCX, PPTX, TXT, HTML, Youtube, etc.
3. **Text Processing Engine**: Text Extraction, OCR, Language Detection.
4. **Knowledge Extraction Engine**: Topics, Subtopics, Definitions, Relationships.
5. **Knowledge Repository**: Structured markdown/DB storage for concepts.
6. **Study Content Generator**: Brief/Detailed Notes, Flashcards, MCQs, Revision Notes.
7. **AI Tutor Engine**: Personal teacher, explain concepts.
8. **Knowledge Chatbot**: Q&A, Concept lookup.
9. **Search Engine**: Search concepts and tags.
10. **Quiz Engine**: MCQ, True/False, Adaptive, Timed.
11. **Flashcard Engine**: Spaced Repetition (Leitner).
12. **Mind Map Engine**: Topic Hierarchy, Visual Learning.
13. **Study Planner**: Weekly/Monthly plans.
14. **Analytics Engine**: Tracking performance and weak areas.
15. **Recommendation Engine**: Suggest next topics.

## DATABASE DESIGN (PostgreSQL)
- **Users**: Profile, Preferences, Progress.
- **Documents**: Source Docs, Metadata.
- **Knowledge Bundles**: Document Knowledge Packages.
- **Concepts**: Definitions, Tags, Difficulty.
- **Notes / Flashcards / Quizzes**: Generated study content.
- **Progress**: Scores, Completion, Retention.

## DEPLOYMENT ARCHITECTURE
- **Frontend**: React, Responsive UI, Glassmorphism.
- **Backend**: FastAPI, REST APIs.
- **AI Layer**: Groq (Llama 3.3).
- **Database**: PostgreSQL & Redis.
- **Containerization**: Docker & Docker Compose.

## PHASED ROADMAP
**Phase 1 (MVP)**
- User Accounts & Authentication
- Database Setup (PostgreSQL)
- PDF Upload
- Notes, Flashcards, Quiz, Mind Map, Basic Chat
- History & Progress Tracking

**Phase 2**
- Glossary, Revision Notes, Exam Question Gen, Analytics

**Phase 3**
- Personal Tutor, Study Planner, Adaptive Learning, Knowledge Graph

**Phase 4**
- Voice Tutor, Mobile App, Multi-Document, Collaborative Learning
