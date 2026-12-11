import { useEffect, useRef, useState } from 'react';
import {
  answerAnalyticsQuestion,
  clearAssistantHistory,
  formatNowTime,
  loadAssistantHistory,
  saveAssistantHistory,
  SUGGESTED_QUESTIONS,
} from '../utils/analyticsAssistantEngine';
import ChartCard from '../components/ui/ChartCard';
import Icon from '../components/ui/Icon';
import './AssistantPage.css';

export default function AssistantPage() {
  const [messages, setMessages] = useState(() => loadAssistantHistory());
  const [inputValue, setInputValue] = useState('');
  const logEndRef = useRef(null);

  useEffect(() => {
    saveAssistantHistory(messages);
  }, [messages]);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [messages]);

  const submitQuestion = (questionText) => {
    const trimmed = questionText.trim();
    if (!trimmed) {
      return;
    }

    const now = formatNowTime();
    const userMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      text: trimmed,
      timestamp: now,
    };

    const reply = answerAnalyticsQuestion(trimmed);
    const assistantMessage = {
      id: `ast-${Date.now() + 1}`,
      role: 'assistant',
      timestamp: now,
      ...reply,
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setInputValue('');
  };

  const handleFormSubmit = (event) => {
    event.preventDefault();
    submitQuestion(inputValue);
  };

  const handleClear = () => {
    setMessages(clearAssistantHistory());
    setInputValue('');
  };

  return (
    <div className="assistant-page">
      <div className="assistant-page__demo-banner" role="note">
        <span className="assistant-page__demo-badge">DEMO / SIMULATED DATA</span>
        <p className="assistant-page__demo-text">
          <strong>Local Rule-Based Assistant (Not a Connected LLM):</strong>{' '}
          Answers are computed deterministically from the dashboard&apos;s
          local simulated datasets with no external AI APIs or API keys.
          Conversation history persists locally in <code>localStorage</code>.
        </p>
      </div>

      <div className="assistant-page__toolbar">
        <div>
          <h2 className="assistant-page__heading">AI Analytics Assistant</h2>
          <p className="assistant-page__subheading">
            Ask rule-based questions across Seller, Creator, Campaign, Matching,
            ROI, Fraud, Platform Health, and Admin Alerts datasets.
          </p>
        </div>

        <button
          type="button"
          className="assistant-page__clear-btn"
          onClick={handleClear}
        >
          Clear Conversation
        </button>
      </div>

      <ChartCard
        title="Suggested Questions"
        subtitle="Click any question to query the local simulated analytics datasets"
      >
        <div className="assistant-suggestions">
          {SUGGESTED_QUESTIONS.map((question) => (
            <button
              key={question}
              type="button"
              className="assistant-suggestions__chip"
              onClick={() => submitQuestion(question)}
            >
              {question}
            </button>
          ))}
        </div>
      </ChartCard>

      <ChartCard
        title="Conversation"
        subtitle="Rule-based Q&A grounded in current mock dataset values"
        action={
          <span className="assistant-page__rule-badge">
            Local Rule Engine · Zero External Calls
          </span>
        }
      >
        <div className="assistant-chat">
          <div
            className="assistant-chat__log"
            role="log"
            aria-live="polite"
            aria-label="Analytics assistant conversation history"
          >
            {messages.map((msg) =>
              msg.role === 'user' ? (
                <div key={msg.id} className="assistant-msg assistant-msg--user">
                  <div className="assistant-msg__bubble assistant-msg__bubble--user">
                    <p className="assistant-msg__text">{msg.text}</p>
                    <span className="assistant-msg__time">{msg.timestamp}</span>
                  </div>
                </div>
              ) : (
                <div
                  key={msg.id}
                  className="assistant-msg assistant-msg--assistant"
                >
                  <div className="assistant-msg__avatar" aria-hidden="true">
                    <Icon name="sparkles" size={16} />
                  </div>

                  <div className="assistant-msg__bubble assistant-msg__bubble--assistant">
                    <p className="assistant-msg__answer">{msg.answer}</p>

                    {msg.kpis && msg.kpis.length > 0 && (
                      <dl className="assistant-msg__kpis">
                        {msg.kpis.map((kpi) => (
                          <div key={kpi.label} className="assistant-msg__kpi">
                            <dt>{kpi.label}</dt>
                            <dd>{kpi.value}</dd>
                          </div>
                        ))}
                      </dl>
                    )}

                    {msg.insights && msg.insights.length > 0 && (
                      <div className="assistant-msg__section">
                        <span className="assistant-msg__section-label">
                          Key Insights
                        </span>
                        <ul className="assistant-msg__insights">
                          {msg.insights.map((item, idx) => (
                            <li key={idx}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    {msg.followUps && msg.followUps.length > 0 && (
                      <div className="assistant-msg__section">
                        <span className="assistant-msg__section-label">
                          Suggested Follow-Ups
                        </span>
                        <div className="assistant-msg__followups">
                          {msg.followUps.map((fq) => (
                            <button
                              key={fq}
                              type="button"
                              className="assistant-msg__followup-btn"
                              onClick={() => submitQuestion(fq)}
                            >
                              {fq}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="assistant-msg__footer">
                      <span className="assistant-msg__sources">
                        Sources:{' '}
                        {msg.dataSources && msg.dataSources.length > 0
                          ? msg.dataSources.join(', ')
                          : 'Rule Engine Fallback'}
                      </span>
                      <span className="assistant-msg__time">
                        {msg.timestamp}
                      </span>
                    </div>
                  </div>
                </div>
              )
            )}
            <div ref={logEndRef} />
          </div>

          <form className="assistant-chat__composer" onSubmit={handleFormSubmit}>
            <label
              htmlFor="assistant-question-input"
              className="assistant-chat__sr-only"
            >
              Ask an analytics question
            </label>
            <input
              id="assistant-question-input"
              type="text"
              className="assistant-chat__input"
              placeholder="Ask about creator engagement, campaign ROI, high-risk creators, sellers, matching, or health..."
              value={inputValue}
              onChange={(event) => setInputValue(event.target.value)}
            />
            <button
              type="submit"
              className="assistant-chat__send-btn"
              disabled={!inputValue.trim()}
            >
              Send
            </button>
          </form>
        </div>
      </ChartCard>
    </div>
  );
}
