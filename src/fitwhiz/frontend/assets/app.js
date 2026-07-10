(() => {
  const pages = [...document.querySelectorAll('[data-page-view]')];
  const navItems = [...document.querySelectorAll('[data-page]')];
  const sidebar = document.getElementById('sidebar');
  const sidebarToggle = document.getElementById('sidebarToggle');
  const chatLayout = document.querySelector('.chat-layout');
  const chatContext = document.getElementById('chatContext');
  const contextToggle = document.getElementById('contextToggle');
  const contextPanelContent = document.getElementById('contextPanelContent');
  const chatHistoryButton = document.getElementById('chatHistoryButton');
  const chatHistoryPanel = document.getElementById('chatHistoryPanel');
  const closeChatHistory = document.getElementById('closeChatHistory');
  const chatHistoryList = document.getElementById('chatHistoryList');
  const menuButton = document.getElementById('menuButton');
  const overlay = document.getElementById('sidebarOverlay');
  const toast = document.getElementById('toast');
  const mealModal = document.getElementById('mealModal');
  const workoutModal = document.getElementById('workoutModal');
  const workoutTemplateModal = document.getElementById('workoutTemplateModal');
  const mealPlanTemplateModal = document.getElementById('mealPlanTemplateModal');
  const deleteConfirmModal = document.getElementById('deleteConfirmModal');
  const deleteConfirmText = document.getElementById('deleteConfirmText');
  const cancelTemplateDelete = document.getElementById('cancelTemplateDelete');
  const confirmTemplateDelete = document.getElementById('confirmTemplateDelete');
  const mealForm = document.getElementById('mealForm');
  const workoutForm = document.getElementById('workoutForm');
  const workoutTemplateForm = document.getElementById('workoutTemplateForm');
  const mealPlanTemplateForm = document.getElementById('mealPlanTemplateForm');
  const profileForm = document.getElementById('profileForm');
  const goalRate = document.getElementById('weeklyWeightChange');
  const goalRateOutput = document.getElementById('goalRateOutput');
  const targetResults = document.getElementById('targetResults');
  const exerciseRows = document.getElementById('exerciseRows');
  const templateExerciseRows = document.getElementById('templateExerciseRows');
  const mealPlanRows = document.getElementById('mealPlanRows');
  const validPages = new Set(pages.map((page) => page.dataset.pageView));
  const currentDate = new Date();
  document.getElementById('dashboardDate').textContent = currentDate.toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });

  function setSidebarCollapsed(collapsed, persist = true) {
    sidebar.classList.toggle('collapsed', collapsed);
    sidebarToggle.setAttribute('aria-expanded', String(!collapsed));
    sidebarToggle.setAttribute('aria-label', collapsed ? 'Expand sidebar' : 'Collapse sidebar');
    if (persist) localStorage.setItem('fitwhiz_sidebar_collapsed', String(collapsed));
  }

  setSidebarCollapsed(localStorage.getItem('fitwhiz_sidebar_collapsed') === 'true', false);
  sidebarToggle.addEventListener('click', () => setSidebarCollapsed(!sidebar.classList.contains('collapsed')));

  function setContextCollapsed(collapsed, persist = true) {
    chatLayout.classList.toggle('context-collapsed', collapsed);
    chatContext.classList.toggle('collapsed', collapsed);
    contextPanelContent.hidden = collapsed;
    contextToggle.setAttribute('aria-expanded', String(!collapsed));
    contextToggle.setAttribute('aria-label', collapsed ? 'Expand Today at a glance' : 'Collapse Today at a glance');
    if (persist) localStorage.setItem('fitwhiz_context_collapsed', String(collapsed));
  }

  setContextCollapsed(localStorage.getItem('fitwhiz_context_collapsed') === 'true', false);
  contextToggle.addEventListener('click', () => setContextCollapsed(!chatContext.classList.contains('collapsed')));

  function openLog(kind, mealType = '') {
    const modal = kind === 'meal' ? mealModal : workoutModal;
    if (!modal) return;
    if (kind === 'meal') {
      const selectedType = ['breakfast', 'lunch', 'dinner', 'snack'].includes(mealType) ? mealType : mealForm.elements.meal_type.value || 'breakfast';
      mealForm.elements.meal_type.value = selectedType;
      const label = selectedType.charAt(0).toUpperCase() + selectedType.slice(1);
      document.getElementById('mealLogTitle').textContent = mealType ? `Add to ${label}` : 'Add food';
    }
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    modal.querySelector('input, select, textarea')?.focus();
  }

  function openTemplate(kind) {
    const modal = kind === 'workout' ? workoutTemplateModal : mealPlanTemplateModal;
    if (!modal) return;
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    modal.querySelector('input, select, textarea')?.focus();
  }

  function closeLogs() {
    [mealModal, workoutModal, workoutTemplateModal, mealPlanTemplateModal].filter(Boolean).forEach((modal) => {
      modal.classList.remove('open');
      modal.setAttribute('aria-hidden', 'true');
    });
  }

  let templatePendingDeletion = null;
  let templateDeleteTrigger = null;

  function closeDeleteConfirmation() {
    deleteConfirmModal.classList.remove('open');
    deleteConfirmModal.setAttribute('aria-hidden', 'true');
    templatePendingDeletion = null;
    templateDeleteTrigger?.focus();
    templateDeleteTrigger = null;
  }

  function requestTemplateDeletion(template, trigger) {
    templatePendingDeletion = template;
    templateDeleteTrigger = trigger;
    deleteConfirmText.textContent = `“${template.name}” will be permanently removed. Logged meals and workouts will not be affected.`;
    deleteConfirmModal.classList.add('open');
    deleteConfirmModal.setAttribute('aria-hidden', 'false');
    cancelTemplateDelete.focus();
  }

  document.addEventListener('click', (event) => {
    const openButton = event.target.closest('[data-open-log]');
    if (openButton) openLog(openButton.dataset.openLog, openButton.dataset.mealType);
    const templateButton = event.target.closest('[data-open-template]');
    if (templateButton) openTemplate(templateButton.dataset.openTemplate);

    if (event.target.closest('[data-close-log]')) closeLogs();
    if (event.target === deleteConfirmModal) closeDeleteConfirmation();
    else if (event.target.classList.contains('log-modal')) closeLogs();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (!chatHistoryPanel.hidden) {
        setHistoryOpen(false);
        chatHistoryButton.focus();
      } else if (deleteConfirmModal.classList.contains('open')) closeDeleteConfirmation();
      else closeLogs();
    }
  });
  cancelTemplateDelete.addEventListener('click', closeDeleteConfirmation);

  function navigate(pageName, updateHash = true) {
    const target = validPages.has(pageName) ? pageName : 'dashboard';
    pages.forEach((page) => page.classList.toggle('active', page.dataset.pageView === target));
    navItems.forEach((item) => item.classList.toggle('active', item.dataset.page === target));
    if (updateHash && location.hash.slice(1) !== target) history.pushState(null, '', `#${target}`);
    closeMenu();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function closeMenu() {
    sidebar.classList.remove('open');
    overlay.classList.remove('visible');
    menuButton.setAttribute('aria-expanded', 'false');
  }

  menuButton.addEventListener('click', () => {
    const isOpen = sidebar.classList.toggle('open');
    overlay.classList.toggle('visible', isOpen);
    menuButton.setAttribute('aria-expanded', String(isOpen));
  });
  overlay.addEventListener('click', closeMenu);
  navItems.forEach((item) => item.addEventListener('click', (event) => {
    event.preventDefault();
    navigate(item.dataset.page);
  }));
  document.querySelectorAll('[data-go]').forEach((button) => button.addEventListener('click', () => navigate(button.dataset.go)));
  window.addEventListener('popstate', () => navigate(location.hash.slice(1), false));
  navigate(location.hash.slice(1) || 'dashboard', false);

  function showToast(message) {
    toast.textContent = message;
    toast.classList.add('visible');
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.remove('visible'), 2600);
  }

  document.querySelectorAll('.check-row').forEach((row) => {
    const checkbox = row.querySelector('input');
    checkbox.addEventListener('change', () => {
      row.classList.toggle('done', checkbox.checked);
      showToast(checkbox.checked ? 'Nice work — marked complete.' : 'Moved back to your plan.');
    });
  });

  const conversation = document.getElementById('conversation');
  const input = document.getElementById('chatInput');
  const sendButton = document.getElementById('sendButton');
  const suggestions = document.getElementById('suggestionChips');
  let sessionId = localStorage.getItem('fitwhiz_session_id') || sessionStorage.getItem('fitwhiz_session_id');
  if (sessionId) {
    localStorage.setItem('fitwhiz_session_id', sessionId);
    sessionStorage.removeItem('fitwhiz_session_id');
  }
  let sending = false;

  function escapeHtml(value) {
    const node = document.createElement('div');
    node.textContent = value;
    return node.innerHTML;
  }

  function formatInline(value) {
    return escapeHtml(value)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>');
  }

  function tableCells(line) {
    return line.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());
  }

  function formatMessage(value) {
    const lines = String(value || '').replace(/\r\n?/g, '\n').split('\n');
    const html = [];
    let index = 0;
    while (index < lines.length) {
      const line = lines[index].trim();
      if (!line) { index += 1; continue; }
      const heading = line.match(/^(#{2,4})\s+(.+)$/);
      if (heading) {
        const level = heading[1].length;
        html.push(`<h${level}>${formatInline(heading[2])}</h${level}>`);
        index += 1;
        continue;
      }
      if (/^(-{3,}|\*{3,})$/.test(line)) {
        html.push('<hr>');
        index += 1;
        continue;
      }
      if (line.includes('|') && index + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1])) {
        const headers = tableCells(line);
        index += 2;
        const rows = [];
        while (index < lines.length && lines[index].includes('|') && lines[index].trim()) {
          rows.push(tableCells(lines[index]));
          index += 1;
        }
        html.push(`<div class="message-table-wrap"><table><thead><tr>${headers.map((cell) => `<th>${formatInline(cell)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${formatInline(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
        continue;
      }
      const unordered = line.match(/^[-*]\s+(.+)$/);
      const ordered = line.match(/^\d+[.)]\s+(.+)$/);
      if (unordered || ordered) {
        const tag = unordered ? 'ul' : 'ol';
        const items = [];
        while (index < lines.length) {
          const item = lines[index].trim().match(unordered ? /^[-*]\s+(.+)$/ : /^\d+[.)]\s+(.+)$/);
          if (!item) break;
          items.push(`<li>${formatInline(item[1])}</li>`);
          index += 1;
        }
        html.push(`<${tag}>${items.join('')}</${tag}>`);
        continue;
      }
      const paragraph = [line];
      index += 1;
      while (index < lines.length && lines[index].trim() && !/^(#{2,4})\s+|^[-*]\s+|^\d+[.)]\s+|^(-{3,}|\*{3,})$/.test(lines[index].trim())) {
        if (lines[index].includes('|') && index + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1])) break;
        paragraph.push(lines[index].trim());
        index += 1;
      }
      html.push(`<p>${paragraph.map(formatInline).join('<br>')}</p>`);
    }
    return html.join('');
  }

  function messageTime(value) {
    if (!value) return 'Just now';
    const timestamp = new Date(value);
    return Number.isNaN(timestamp.valueOf())
      ? 'Just now'
      : timestamp.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
  }

  function appendMessage(role, text, createdAt) {
    const message = document.createElement('div');
    const assistant = role === 'assistant';
    message.className = `message ${assistant ? 'assistant-message' : 'user-message'}`;
    message.innerHTML = `
      ${assistant ? '<div class="assistant-avatar"><svg viewBox="0 0 24 24"><path d="m12 3 1.5 5L18 10l-4.5 2L12 17l-1.5-5L6 10l4.5-2L12 3Z"/></svg></div>' : ''}
      <div class="message-content">
        <div class="message-meta"><strong>${assistant ? 'FitWhiz' : 'You'}</strong><span>${messageTime(createdAt)}</span></div>
        <div class="message-bubble">${formatMessage(text)}</div>
      </div>`;
    conversation.appendChild(message);
    conversation.scrollTo({ top: conversation.scrollHeight, behavior: 'smooth' });
    return message;
  }

  function appendTyping() {
    const message = document.createElement('div');
    message.className = 'message assistant-message';
    message.setAttribute('role', 'status');
    message.innerHTML = '<div class="assistant-avatar"><svg viewBox="0 0 24 24"><path d="m12 3 1.5 5L18 10l-4.5 2L12 17l-1.5-5L6 10l4.5-2L12 3Z"/></svg></div><div class="typing-bubble message-bubble"><span class="typing-label">FitWhiz is thinking</span><i></i><i></i><i></i></div>';
    conversation.appendChild(message);
    conversation.scrollTo({ top: conversation.scrollHeight, behavior: 'smooth' });
    return message;
  }

  function clearConversation() {
    conversation.replaceChildren();
  }

  function restoreWelcome() {
    clearConversation();
    appendMessage('assistant', 'What would you like help with?');
  }

  async function readError(response) {
    try {
      const body = await response.json();
      if (typeof body.detail === 'string') return body.detail;
      if (typeof body.error?.message === 'string') return body.error.message;
      if (Array.isArray(body.detail)) return body.detail.map((item) => item.msg).join(' ');
    } catch (_) {
      // Fall back to the HTTP status when the response does not contain JSON.
    }
    return `Request failed with ${response.status}`;
  }

  function setHistoryOpen(open) {
    chatHistoryPanel.hidden = !open;
    chatHistoryButton.setAttribute('aria-expanded', String(open));
    if (open) loadSessionHistory();
  }

  function renderSessionHistory(sessions) {
    if (!sessions.length) {
      chatHistoryList.innerHTML = '<p class="chat-history-state">Your saved conversations will appear here.</p>';
      return;
    }
    chatHistoryList.innerHTML = sessions.map((session) => `
      <div class="chat-history-item${session.id === sessionId ? ' active' : ''}">
        <button class="chat-history-session" type="button" data-load-session="${session.id}">
          <strong>${escapeHtml(session.title)}</strong>
          <span>${escapeHtml(session.preview)}</span>
          <small>${messageTime(session.updated_at)} · ${session.message_count} ${session.message_count === 1 ? 'message' : 'messages'}</small>
        </button>
        <button class="chat-history-delete" type="button" data-delete-session="${session.id}" aria-label="Delete conversation">×</button>
      </div>`).join('');
  }

  async function loadSessionHistory() {
    try {
      const response = await fetch('/v1/sessions');
      if (!response.ok) throw new Error(await readError(response));
      renderSessionHistory((await response.json()).sessions);
    } catch (error) {
      console.error('Unable to load FitWhiz session history', error);
      chatHistoryList.innerHTML = '<p class="chat-history-state">Conversation history is unavailable right now.</p>';
    }
  }

  async function restoreSession(targetSessionId = sessionId) {
    if (!targetSessionId || sending) return;
    try {
      const response = await fetch(`/v1/sessions/${encodeURIComponent(targetSessionId)}`);
      if (response.status === 404) {
        if (targetSessionId === sessionId) {
          sessionId = null;
          localStorage.removeItem('fitwhiz_session_id');
          sessionStorage.removeItem('fitwhiz_session_id');
        }
        await loadSessionHistory();
        return;
      }
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      sessionId = data.id;
      localStorage.setItem('fitwhiz_session_id', sessionId);
      sessionStorage.removeItem('fitwhiz_session_id');
      clearConversation();
      data.messages.forEach((message) => appendMessage(message.role, message.content, message.created_at));
      setHistoryOpen(false);
      input.focus();
    } catch (error) {
      console.error('Unable to restore FitWhiz session', error);
      showToast('Previous chat could not be restored. You can still start a new one.');
    }
  }

  async function sendMessage(messageText) {
    const text = messageText.trim();
    if (!text || sending) return;
    sending = true;
    sendButton.disabled = true;
    sendButton.setAttribute('aria-busy', 'true');
    conversation.setAttribute('aria-busy', 'true');
    input.value = '';
    input.style.height = 'auto';
    suggestions?.remove();
    appendMessage('user', text);
    const typing = appendTyping();
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 45_000);

    try {
      const payload = { message: text, client_message_id: crypto.randomUUID() };
      if (sessionId) payload.session_id = sessionId;
      const response = await fetch('/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      sessionId = data.session_id;
      localStorage.setItem('fitwhiz_session_id', sessionId);
      sessionStorage.removeItem('fitwhiz_session_id');
      typing.remove();
      appendMessage('assistant', data.message || 'I’m here. What would you like to work on?');
      await loadSessionHistory();
      if (data.data_changed) await refreshDashboard();
    } catch (error) {
      typing.remove();
      const detail = error.name === 'AbortError'
        ? 'The request took too long. Please try again.'
        : error.message || 'Please try again.';
      appendMessage('assistant', `I couldn’t complete that request. ${detail}`);
      console.error(error);
    } finally {
      clearTimeout(timeout);
      sending = false;
      sendButton.disabled = false;
      sendButton.removeAttribute('aria-busy');
      conversation.removeAttribute('aria-busy');
      input.focus();
    }
  }

  sendButton.addEventListener('click', () => sendMessage(input.value));
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      sendMessage(input.value);
    }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight, 100)}px`;
  });
  document.querySelectorAll('.suggestion-chips button').forEach((button) => button.addEventListener('click', () => sendMessage(button.textContent)));
  document.querySelectorAll('[data-chat-prompt]').forEach((button) => button.addEventListener('click', () => {
    navigate('coach');
    input.value = button.dataset.chatPrompt;
    input.dispatchEvent(new Event('input'));
    input.focus();
  }));
  chatHistoryButton.addEventListener('click', () => setHistoryOpen(chatHistoryPanel.hidden));
  closeChatHistory.addEventListener('click', () => setHistoryOpen(false));
  chatHistoryList.addEventListener('click', async (event) => {
    const deleteButton = event.target.closest('[data-delete-session]');
    if (deleteButton) {
      const deletedSessionId = deleteButton.dataset.deleteSession;
      try {
        const response = await fetch(`/v1/sessions/${encodeURIComponent(deletedSessionId)}`, { method: 'DELETE' });
        if (!response.ok && response.status !== 404) throw new Error(await readError(response));
        if (deletedSessionId === sessionId) {
          sessionId = null;
          localStorage.removeItem('fitwhiz_session_id');
          restoreWelcome();
        }
        await loadSessionHistory();
        showToast('Conversation deleted.');
      } catch (error) {
        showToast(`Could not delete conversation: ${error.message}`);
      }
      return;
    }
    const sessionButton = event.target.closest('[data-load-session]');
    if (sessionButton) await restoreSession(sessionButton.dataset.loadSession);
  });
  document.addEventListener('click', (event) => {
    if (!chatHistoryPanel.hidden && !chatHistoryPanel.contains(event.target) && !chatHistoryButton.contains(event.target)) setHistoryOpen(false);
  });
  function describeGoalRate(value) {
    const rate = Number(value);
    if (rate < 0) return `Lose ${Math.abs(rate)} kg/week`;
    if (rate > 0) return `Gain ${rate} kg/week`;
    return 'Maintain weight';
  }

  function splitList(value) {
    return String(value || '').split(',').map((item) => item.trim()).filter(Boolean);
  }

  function renderProfileTargets(data) {
    document.getElementById('resultBmi').textContent = data.bmi.toFixed(1);
    document.getElementById('resultBmiCategory').textContent = data.bmi_category;
    document.getElementById('resultCalories').textContent = data.target_calories.toLocaleString();
    const adjustment = data.calorie_adjustment === 0 ? 'maintenance' : `${data.calorie_adjustment > 0 ? '+' : ''}${data.calorie_adjustment} kcal/day`;
    document.getElementById('resultMaintenance').textContent = `Maintenance ${data.maintenance_calories.toLocaleString()} · ${adjustment}`;
    document.getElementById('resultProtein').textContent = `${data.protein_g}g`;
    document.getElementById('resultCarbs').textContent = `${data.carbs_g}g`;
    document.getElementById('resultFat').textContent = `${data.fat_g}g`;
    document.getElementById('resultGoalBadge').textContent = describeGoalRate(data.profile.weekly_weight_change_kg);
    document.getElementById('targetNote').textContent = data.note;
    targetResults.hidden = false;
  }

  function populateProfile(data) {
    const profile = data.profile;
    Object.entries(profile).forEach(([name, value]) => {
      const field = profileForm.elements[name];
      if (!field || value === null || value === undefined) return;
      field.value = Array.isArray(value) ? value.join(', ') : value;
    });
    goalRateOutput.textContent = describeGoalRate(goalRate.value);
  }

  goalRate.addEventListener('input', () => {
    goalRateOutput.textContent = describeGoalRate(goalRate.value);
  });

  profileForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(profileForm));
    const payload = {
      display_name: values.display_name || null,
      age_years: Number(values.age_years),
      calculation_sex: values.calculation_sex,
      height_cm: Number(values.height_cm),
      current_weight_kg: Number(values.current_weight_kg),
      goal_weight_kg: values.goal_weight_kg ? Number(values.goal_weight_kg) : null,
      weekly_weight_change_kg: Number(values.weekly_weight_change_kg),
      main_goal: values.main_goal,
      activity_level: values.activity_level,
      dietary_preferences: splitList(values.dietary_preferences),
      allergies: splitList(values.allergies),
      injuries: splitList(values.injuries),
      equipment: splitList(values.equipment),
    };
    const saveButton = document.getElementById('saveProfileButton');
    saveButton.disabled = true;
    try {
      const response = await fetch('/v1/profile', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      renderProfileTargets(data);
      await refreshDashboard();
      showToast('Profile and daily targets saved.');
      targetResults.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } catch (error) {
      showToast(`Could not save profile: ${error.message}`);
    } finally {
      saveButton.disabled = false;
    }
  });

  async function loadProfile() {
    try {
      const response = await fetch('/v1/profile');
      if (response.status === 404) return;
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      populateProfile(data);
      renderProfileTargets(data);
    } catch (error) {
      console.error('Unable to load profile', error);
    }
  }
  document.getElementById('newChatButton').addEventListener('click', async () => {
    if (sending) return;
    sessionId = null;
    localStorage.removeItem('fitwhiz_session_id');
    sessionStorage.removeItem('fitwhiz_session_id');
    restoreWelcome();
    setHistoryOpen(false);
    await loadSessionHistory();
    showToast('New conversation started.');
    input.focus();
  });

  function localDateTimeValue(date = new Date()) {
    const offset = date.getTimezoneOffset() * 60_000;
    return new Date(date - offset).toISOString().slice(0, 16);
  }

  function setupFoodSearch() {
    const nameInput = mealForm.elements.name;
    const options = document.getElementById('foodOptions');
    const state = { timer: null, controller: null, request: 0, results: [], active: -1, selectedName: '', selection: null };

    function closeOptions() {
      options.hidden = true;
      nameInput.setAttribute('aria-expanded', 'false');
      nameInput.removeAttribute('aria-activedescendant');
      state.active = -1;
    }

    function renderSearchState(message, isError = false) {
      state.results = [];
      state.active = -1;
      options.innerHTML = `<p class="exercise-search-state${isError ? ' error' : ''}" role="status">${escapeHtml(message)}</p>`;
      options.hidden = false;
      nameInput.setAttribute('aria-expanded', 'true');
    }

    function setActive(index) {
      const optionElements = [...options.querySelectorAll('[role="option"]')];
      if (!optionElements.length) return;
      state.active = (index + optionElements.length) % optionElements.length;
      optionElements.forEach((option, optionIndex) => {
        const selected = optionIndex === state.active;
        option.classList.toggle('active', selected);
        option.setAttribute('aria-selected', String(selected));
      });
      const activeOption = optionElements[state.active];
      nameInput.setAttribute('aria-activedescendant', activeOption.id);
      activeOption.scrollIntoView({ block: 'nearest' });
    }

    function selectFood(result) {
      state.selectedName = result.name;
      nameInput.value = result.name;
      mealForm.elements.quantity.value = result.quantity;
      mealForm.elements.unit.value = result.unit;
      Object.entries(result.nutrition).forEach(([field, value]) => {
        if (mealForm.elements[field]) mealForm.elements[field].value = value ?? 0;
      });
      state.selection = {
        quantity: Number(result.quantity),
        nutrition: Object.fromEntries(Object.entries(result.nutrition).map(([field, value]) => [field, Number(value || 0)])),
      };
      closeOptions();
      mealForm.elements.quantity.focus();
    }

    function renderOptions(results) {
      state.results = results;
      state.active = -1;
      if (!results.length) {
        renderSearchState('No matches. You can keep your custom food name.');
        return;
      }
      options.innerHTML = results.map((result, index) => {
        const icon = result.source === 'history' ? '↺' : '🍽️';
        const source = result.source === 'history'
          ? `${result.usage_count} prior ${result.usage_count === 1 ? 'entry' : 'entries'}`
          : result.category;
        const macros = `${Math.round(result.nutrition.calories)} kcal · ${Math.round(result.nutrition.protein_g)}g protein`;
        return `<button type="button" id="food-option-${index}" class="food-option" role="option" aria-selected="false" data-index="${index}"><span class="exercise-option-placeholder" aria-hidden="true">${icon}</span><span><strong>${escapeHtml(result.name)}</strong><small>${escapeHtml(result.serving_description)} · ${escapeHtml(source || 'Food catalog')}</small><small>${escapeHtml(macros)}</small></span></button>`;
      }).join('');
      options.hidden = false;
      nameInput.setAttribute('aria-expanded', 'true');
      options.querySelectorAll('.food-option').forEach((option) => {
        option.addEventListener('mousedown', (event) => event.preventDefault());
        option.addEventListener('click', () => selectFood(results[Number(option.dataset.index)]));
      });
    }

    async function searchFoods() {
      const query = nameInput.value.trim();
      const requestNumber = ++state.request;
      state.controller?.abort();
      state.controller = new AbortController();
      renderSearchState('Searching foods…');
      try {
        const response = await fetch(`/v1/foods?q=${encodeURIComponent(query)}&limit=8`, { signal: state.controller.signal });
        if (!response.ok) throw new Error(await readError(response));
        const data = await response.json();
        if (requestNumber === state.request) renderOptions(data.foods);
      } catch (error) {
        if (error.name !== 'AbortError' && requestNumber === state.request) renderSearchState(`Search unavailable: ${error.message}`, true);
      }
    }

    nameInput.addEventListener('input', () => {
      state.request += 1;
      clearTimeout(state.timer);
      state.controller?.abort();
      if (nameInput.value !== state.selectedName) {
        state.selectedName = '';
        state.selection = null;
      }
      const query = nameInput.value.trim();
      if (!query) {
        closeOptions();
        return;
      }
      if (query.length < 2) {
        renderSearchState('Type at least 2 characters to see food suggestions.');
        return;
      }
      renderSearchState('Searching foods…');
      state.timer = setTimeout(searchFoods, 200);
    });
    nameInput.addEventListener('focus', () => {
      const query = nameInput.value.trim();
      if (!query) renderSearchState('Type at least 2 characters to see food suggestions.');
      else if (query.length < 2) renderSearchState('Type at least 2 characters to see food suggestions.');
      else if (options.childElementCount) {
        options.hidden = false;
        nameInput.setAttribute('aria-expanded', 'true');
      } else searchFoods();
    });
    nameInput.addEventListener('blur', () => setTimeout(closeOptions, 120));
    mealForm.elements.quantity.addEventListener('input', () => {
      if (!state.selection) return;
      const quantity = Number(mealForm.elements.quantity.value);
      if (!Number.isFinite(quantity) || quantity <= 0 || state.selection.quantity <= 0) return;
      const ratio = quantity / state.selection.quantity;
      Object.entries(state.selection.nutrition).forEach(([field, value]) => {
        mealForm.elements[field].value = Number((value * ratio).toFixed(2));
      });
    });
    nameInput.addEventListener('keydown', (event) => {
      if (options.hidden) return;
      if (event.key === 'ArrowDown') { event.preventDefault(); setActive(state.active + 1); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); setActive(state.active - 1); }
      else if (event.key === 'Enter' && state.active >= 0) { event.preventDefault(); selectFood(state.results[state.active]); }
      else if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); closeOptions(); }
      else if (event.key === 'Tab') closeOptions();
    });

    return () => {
      clearTimeout(state.timer);
      state.controller?.abort();
      state.request += 1;
      state.results = [];
      state.selectedName = '';
      state.selection = null;
      options.replaceChildren();
      closeOptions();
    };
  }

  let exerciseSearchNumber = 0;

  function addExerciseRow(values = {}, container = exerciseRows) {
    const row = document.createElement('div');
    row.className = 'exercise-row';
    const searchNumber = ++exerciseSearchNumber;
    const listId = `exercise-options-${searchNumber}`;
    const inputId = `exercise-name-${searchNumber}`;
    row.innerHTML = `
      <div class="exercise-search-field">
        <label for="${inputId}">Exercise</label>
        <input id="${inputId}" name="exercise_name" required maxlength="200" value="${escapeHtml(values.exercise_name || values.name || '')}" placeholder="Search or enter your own" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="${listId}" autocomplete="off" />
        <input name="catalog_exercise_id" type="hidden" value="${escapeHtml(values.catalog_exercise_id || '')}" />
        <div class="exercise-options" id="${listId}" role="listbox" hidden></div>
      </div>
      <label>Sets<input name="sets" required type="number" min="1" max="100" value="${values.sets || ''}" /></label>
      <label>Reps<input name="reps" type="number" min="1" value="${values.reps || ''}" /></label>
      <label>Weight kg<input name="weight_kg" type="number" min="0" step="0.1" value="${values.weight_kg ?? values.weight ?? ''}" /></label>
      <label>Duration sec<input name="duration_seconds" type="number" min="1" value="${values.duration_seconds ?? values.duration ?? ''}" /></label>
      <button type="button" class="remove-exercise" aria-label="Remove exercise">×</button>
      <div class="exercise-detail-card" hidden></div>`;
    const nameInput = row.querySelector('[name="exercise_name"]');
    const catalogIdInput = row.querySelector('[name="catalog_exercise_id"]');
    const options = row.querySelector('.exercise-options');
    const detailCard = row.querySelector('.exercise-detail-card');
    const state = { timer: null, controller: null, request: 0, detailRequest: 0, results: [], active: -1, selectedName: nameInput.value };

    function closeOptions() {
      options.hidden = true;
      nameInput.setAttribute('aria-expanded', 'false');
      nameInput.removeAttribute('aria-activedescendant');
      state.active = -1;
    }

    function renderSearchState(message) {
      state.results = [];
      state.active = -1;
      options.innerHTML = `<p class="exercise-search-state" role="status">${escapeHtml(message)}</p>`;
      options.hidden = false;
      nameInput.setAttribute('aria-expanded', 'true');
    }

    function setActive(index) {
      const optionElements = [...options.querySelectorAll('[role="option"]')];
      if (!optionElements.length) return;
      state.active = (index + optionElements.length) % optionElements.length;
      optionElements.forEach((option, optionIndex) => {
        const selected = optionIndex === state.active;
        option.classList.toggle('active', selected);
        option.setAttribute('aria-selected', String(selected));
      });
      const activeOption = optionElements[state.active];
      nameInput.setAttribute('aria-activedescendant', activeOption.id);
      activeOption.scrollIntoView({ block: 'nearest' });
    }

    function renderSelectedExercise(result) {
      const media = result.thumbnail_url
        ? `<img src="${escapeHtml(result.thumbnail_url)}" alt="" width="72" height="72" />`
        : '<span class="exercise-media-placeholder" aria-hidden="true">↗</span>';
      const meta = [result.equipment, result.target, result.body_part].filter(Boolean).map(escapeHtml).join(' · ');
      detailCard.innerHTML = `
        <div class="exercise-selection">${media}<div><strong>${escapeHtml(result.name)}</strong><small>${meta || 'From your workout history'}</small>${result.thumbnail_url ? '<small class="media-credit">© Gym visual · gymvisual.com</small>' : ''}</div></div>
        ${result.id ? '<button type="button" class="exercise-detail-toggle">View technique</button>' : ''}`;
      detailCard.hidden = false;
      detailCard.querySelector('.exercise-detail-toggle')?.addEventListener('click', () => loadExerciseDetail(result.id));
    }

    async function loadExerciseDetail(exerciseId) {
      const detailRequest = ++state.detailRequest;
      detailCard.hidden = false;
      detailCard.innerHTML = '<p class="exercise-search-state" role="status">Loading exercise details…</p>';
      try {
        const response = await fetch(`/v1/exercises/${encodeURIComponent(exerciseId)}`);
        if (!response.ok) throw new Error(await readError(response));
        const exercise = await response.json();
        if (detailRequest !== state.detailRequest) return;
        const mediaUrl = exercise.gif_url || exercise.thumbnail_url;
        const media = mediaUrl
          ? `<img class="exercise-technique-media" src="${escapeHtml(mediaUrl)}" alt="${escapeHtml(exercise.name)} technique" width="180" height="180" />`
          : '<span class="exercise-media-placeholder large" aria-hidden="true">↗</span>';
        detailCard.innerHTML = `
          <div class="exercise-technique">
            <div>${media}${mediaUrl ? '<a class="media-credit" href="https://gymvisual.com/" target="_blank" rel="noreferrer">© Gym visual · gymvisual.com</a>' : ''}</div>
            <div><strong>${escapeHtml(exercise.name)}</strong><small>${[exercise.equipment, exercise.target, exercise.body_part].map(escapeHtml).join(' · ')}</small>
              <p>${escapeHtml(exercise.instructions)}</p>
              <ol>${exercise.instruction_steps.map((step) => `<li>${escapeHtml(step)}</li>`).join('')}</ol>
              <small>Primary: ${escapeHtml(exercise.muscle_group)}${exercise.secondary_muscles.length ? ` · Also: ${exercise.secondary_muscles.map(escapeHtml).join(', ')}` : ''}</small>
            </div>
          </div>
          <button type="button" class="exercise-detail-toggle">Hide technique</button>`;
        detailCard.querySelector('.exercise-detail-toggle').addEventListener('click', () => {
          const selected = state.results.find((item) => item.id === exerciseId) || { id: exercise.id, name: exercise.name, equipment: exercise.equipment, target: exercise.target, body_part: exercise.body_part, thumbnail_url: exercise.thumbnail_url };
          renderSelectedExercise(selected);
        });
      } catch (error) {
        if (detailRequest === state.detailRequest) detailCard.innerHTML = `<p class="exercise-search-state error" role="alert">Could not load details: ${escapeHtml(error.message)}</p>`;
      }
    }

    function selectExercise(result) {
      state.detailRequest += 1;
      state.selectedName = result.name;
      nameInput.value = result.name;
      catalogIdInput.value = result.id || '';
      const performance = result.last_performance || {};
      ['sets', 'reps', 'weight_kg', 'duration_seconds'].forEach((field) => {
        const input = row.querySelector(`[name="${field}"]`);
        if (input.value === '' && performance[field] !== null && performance[field] !== undefined) input.value = performance[field];
      });
      closeOptions();
      renderSelectedExercise(result);
      row.querySelector('[name="sets"]').focus();
    }

    function renderOptions(results) {
      state.results = results;
      state.active = -1;
      if (!results.length) {
        renderSearchState('No matches. You can keep your custom exercise name.');
        return;
      }
      options.innerHTML = results.map((result, index) => {
        const media = result.thumbnail_url ? `<img src="${escapeHtml(result.thumbnail_url)}" alt="" width="44" height="44" />` : '<span class="exercise-option-placeholder" aria-hidden="true">↗</span>';
        const meta = [result.equipment, result.target].filter(Boolean).map(escapeHtml).join(' · ') || 'From your history';
        const recent = result.usage_count ? `<small>${result.usage_count} prior ${result.usage_count === 1 ? 'entry' : 'entries'}</small>` : '';
        return `<button type="button" id="${listId}-option-${index}" class="exercise-option" role="option" aria-selected="false" data-index="${index}">${media}<span><strong>${escapeHtml(result.name)}</strong><small>${meta}</small>${recent}</span></button>`;
      }).join('') + (results.some((result) => result.thumbnail_url) ? '<a class="exercise-options-credit" href="https://gymvisual.com/" target="_blank" rel="noreferrer">Media © Gym visual · gymvisual.com</a>' : '');
      options.hidden = false;
      nameInput.setAttribute('aria-expanded', 'true');
      options.querySelectorAll('.exercise-option').forEach((option) => {
        option.addEventListener('mousedown', (event) => event.preventDefault());
        option.addEventListener('pointerdown', (event) => event.preventDefault());
        option.addEventListener('click', () => selectExercise(results[Number(option.dataset.index)]));
      });
    }

    async function searchExercises() {
      const query = nameInput.value.trim();
      const requestNumber = ++state.request;
      state.controller?.abort();
      state.controller = new AbortController();
      renderSearchState('Searching exercises…');
      try {
        const response = await fetch(`/v1/exercises?q=${encodeURIComponent(query)}&limit=8`, { signal: state.controller.signal });
        if (!response.ok) throw new Error(await readError(response));
        const data = await response.json();
        if (requestNumber === state.request) renderOptions(data.exercises);
      } catch (error) {
        if (error.name !== 'AbortError' && requestNumber === state.request) renderSearchState(`Search unavailable: ${error.message}`);
      }
    }

    nameInput.addEventListener('input', () => {
      state.request += 1;
      if (nameInput.value !== state.selectedName) {
        state.detailRequest += 1;
        catalogIdInput.value = '';
        detailCard.hidden = true;
        detailCard.replaceChildren();
      }
      clearTimeout(state.timer);
      state.controller?.abort();
      const query = nameInput.value.trim();
      if (!query) {
        closeOptions();
        return;
      }
      if (query.length < 2) {
        renderSearchState('Type at least 2 characters to see exercise suggestions.');
        return;
      }
      renderSearchState('Searching exercises…');
      state.timer = setTimeout(searchExercises, 250);
    });
    nameInput.addEventListener('focus', () => {
      const query = nameInput.value.trim();
      if (!query || query.length < 2) renderSearchState('Type at least 2 characters to see exercise suggestions.');
      else if (options.childElementCount) {
        options.hidden = false;
        nameInput.setAttribute('aria-expanded', 'true');
      } else searchExercises();
    });
    nameInput.addEventListener('blur', closeOptions);
    nameInput.addEventListener('keydown', (event) => {
      if (options.hidden) return;
      if (event.key === 'ArrowDown') { event.preventDefault(); setActive(state.active + 1); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); setActive(state.active - 1); }
      else if (event.key === 'Enter' && state.active >= 0) { event.preventDefault(); selectExercise(state.results[state.active]); }
      else if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); closeOptions(); }
      else if (event.key === 'Tab') closeOptions();
    });
    row.querySelector('.remove-exercise').addEventListener('click', () => {
      if (container.children.length > 1) {
        clearTimeout(state.timer);
        state.controller?.abort();
        row.remove();
      }
      else showToast('A workout needs at least one exercise.');
    });
    container.appendChild(row);
    if (catalogIdInput.value) loadExerciseDetail(catalogIdInput.value);
  }

  function readExercises(container) {
    return [...container.children].map((row) => {
      const value = (name) => row.querySelector(`[name="${name}"]`).value;
      const optionalNumber = (name) => value(name) === '' ? null : Number(value(name));
      return {
        exercise_name: value('exercise_name'),
        catalog_exercise_id: value('catalog_exercise_id') || null,
        sets: Number(value('sets')),
        reps: optionalNumber('reps'),
        weight_kg: optionalNumber('weight_kg'),
        duration_seconds: optionalNumber('duration_seconds'),
      };
    });
  }

  function addMealPlanRow(values = {}) {
    const nutrition = values.nutrition || {};
    const row = document.createElement('div');
    row.className = 'meal-plan-row';
    row.innerHTML = `
      <label>Meal name<input name="name" required maxlength="200" value="${escapeHtml(values.name || '')}" placeholder="e.g. Oats bowl" /></label>
      <label>Type<select name="meal_type"><option value="breakfast">Breakfast</option><option value="lunch">Lunch</option><option value="dinner">Dinner</option><option value="snack">Snack</option></select></label>
      <label>Amount<input name="quantity" required type="number" min="0.01" step="0.01" value="${values.quantity || 1}" /></label>
      <label>Unit<input name="unit" required maxlength="30" value="${escapeHtml(values.unit || 'serving')}" /></label>
      <label>Calories<input name="calories" required type="number" min="0" step="0.1" value="${nutrition.calories ?? ''}" /></label>
      <label>Protein<input name="protein_g" required type="number" min="0" step="0.1" value="${nutrition.protein_g ?? 0}" /></label>
      <label>Carbs<input name="carbs_g" required type="number" min="0" step="0.1" value="${nutrition.carbs_g ?? 0}" /></label>
      <label>Fat<input name="fat_g" required type="number" min="0" step="0.1" value="${nutrition.fat_g ?? 0}" /></label>
      <button type="button" class="remove-exercise" aria-label="Remove meal">×</button>`;
    row.querySelector('[name="meal_type"]').value = values.meal_type || 'breakfast';
    row.querySelector('.remove-exercise').addEventListener('click', () => {
      if (mealPlanRows.children.length > 1) row.remove();
      else showToast('A meal plan needs at least one meal.');
    });
    mealPlanRows.appendChild(row);
  }

  function readMealPlanItems() {
    return [...mealPlanRows.children].map((row) => {
      const value = (name) => row.querySelector(`[name="${name}"]`).value;
      return {
        name: value('name'),
        meal_type: value('meal_type'),
        quantity: Number(value('quantity')),
        unit: value('unit'),
        nutrition: {
          calories: Number(value('calories')),
          protein_g: Number(value('protein_g')),
          carbs_g: Number(value('carbs_g')),
          fat_g: Number(value('fat_g')),
        },
      };
    });
  }

  function percentage(value, target) {
    return target > 0 ? Math.min(100, Math.round(value / target * 100)) : null;
  }

  function formatDuration(seconds) {
    const minutes = Math.round(Number(seconds || 0) / 60);
    if (minutes < 60) return `${minutes} min`;
    const hours = Math.floor(minutes / 60);
    return `${hours}h ${minutes % 60}m`;
  }

  function makeMealRow(meal, includeDate = false) {
    const when = new Date(meal.eaten_at);
    const timestamp = includeDate
      ? when.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
      : when.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    const nutrition = meal.nutrition;
    const row = document.createElement('div');
    row.className = 'meal-row';
    row.innerHTML = `<span class="food-emoji oats">🍽️</span><div><strong>${escapeHtml(meal.name)}</strong><small>${escapeHtml(meal.meal_type || 'Meal')} · ${timestamp}</small></div><span class="meal-macros"><strong>${Math.round(nutrition.calories)} kcal</strong><small>${Math.round(nutrition.protein_g)}g protein</small></span>`;
    return row;
  }

  function makeWorkoutRow(workout, includeDate = false) {
    const started = workout.started_at ? new Date(workout.started_at) : null;
    const timestamp = !started ? 'Time not recorded' : started.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    const dateLabel = !started ? 'No date' : started.toLocaleDateString([], { month: 'short', day: 'numeric' });
    const details = [`${workout.exercise_count || 0} exercises`];
    if (Number(workout.training_seconds) > 0) details.push(formatDuration(workout.training_seconds));
    if (Number(workout.volume_kg) > 0) details.push(`${Math.round(workout.volume_kg).toLocaleString()} kg volume`);
    const row = document.createElement('div');
    row.className = `workout-log-row${includeDate ? ' workout-history-row' : ''}`;
    row.innerHTML = `<span class="workout-log-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M6 8v8M3 10v4m15-6v8m3-6v4M6 12h12"/></svg></span><div class="workout-log-copy"><strong>${escapeHtml(workout.name)}</strong><small>${timestamp} · ${details.join(' · ')}</small></div>${includeDate ? `<span class="workout-row-date">${dateLabel}</span>` : ''}`;
    return row;
  }

  function renderMealList(element, meals, emptyText, includeDate = false, limit = 8) {
    element.replaceChildren();
    if (!meals.length) {
      element.innerHTML = `<p class="empty-log">${emptyText}</p>`;
      return;
    }
    meals.slice(0, limit).forEach((meal) => element.appendChild(makeMealRow(meal, includeDate)));
  }

  const mealTypes = [
    { id: 'breakfast', label: 'Breakfast', icon: '☀', hint: 'Start steady' },
    { id: 'lunch', label: 'Lunch', icon: '◒', hint: 'Midday fuel' },
    { id: 'dinner', label: 'Dinner', icon: '☾', hint: 'Finish the day' },
    { id: 'snack', label: 'Snacks', icon: '✦', hint: 'Between meals' },
  ];

  function sumMealNutrition(meals) {
    return meals.reduce((total, meal) => {
      ['calories', 'protein_g', 'carbs_g', 'fat_g'].forEach((key) => { total[key] += Number(meal.nutrition?.[key] || 0); });
      return total;
    }, { calories: 0, protein_g: 0, carbs_g: 0, fat_g: 0 });
  }

  function renderNutritionPage(data, targets) {
    const totals = data.totals;
    const calorieTarget = targets.calories;
    const caloriePercent = percentage(totals.calories, calorieTarget) || 0;
    const mealsLogged = data.meals.length;
    document.getElementById('nutritionTodayCalories').textContent = Math.round(totals.calories).toLocaleString();
    document.getElementById('nutritionTodayProtein').textContent = `${Math.round(totals.protein_g)}g`;
    document.getElementById('nutritionTodayCarbs').textContent = `${Math.round(totals.carbs_g)}g`;
    document.getElementById('nutritionTodayFat').textContent = `${Math.round(totals.fat_g)}g`;
    document.getElementById('nutritionProteinGoal').textContent = targets.protein ? `of ${targets.protein}g goal` : 'Daily total';
    document.getElementById('nutritionCarbsGoal').textContent = targets.carbs ? `of ${targets.carbs}g goal` : 'Daily total';
    document.getElementById('nutritionFatGoal').textContent = targets.fat ? `of ${targets.fat}g goal` : 'Daily total';
    document.getElementById('nutritionCalorieProgress').style.width = `${caloriePercent}%`;
    document.getElementById('nutritionCalorieGoal').textContent = calorieTarget
      ? `${Math.max(0, calorieTarget - Math.round(totals.calories)).toLocaleString()} kcal left of ${calorieTarget.toLocaleString()}`
      : 'No calorie goal set';
    document.getElementById('nutritionCalorieMessage').textContent = !mealsLogged
      ? 'Log your first meal to start the day.'
      : calorieTarget && totals.calories >= calorieTarget
        ? 'You’ve reached today’s energy goal.'
        : `${mealsLogged} ${mealsLogged === 1 ? 'item' : 'items'} across ${new Set(data.meals.map((meal) => meal.meal_type)).size} meals.`;
    document.getElementById('nutritionMealCount').textContent = `${mealsLogged} ${mealsLogged === 1 ? 'item' : 'items'} logged`;

    const board = document.getElementById('nutritionMealBoard');
    board.replaceChildren();
    mealTypes.forEach((type) => {
      const meals = data.meals.filter((meal) => meal.meal_type === type.id);
      const mealTotals = sumMealNutrition(meals);
      const card = document.createElement('article');
      card.className = `meal-slot meal-slot-${type.id}`;
      const entries = meals.length
        ? meals.map((meal) => `<div class="meal-slot-entry"><span><strong>${escapeHtml(meal.name)}</strong><small>${escapeHtml(String(meal.quantity))} ${escapeHtml(meal.unit)}</small></span><b>${Math.round(meal.nutrition?.calories || 0)} kcal</b></div>`).join('')
        : `<div class="meal-slot-empty"><span>No food added</span><small>${type.hint}</small></div>`;
      card.innerHTML = `
        <div class="meal-slot-head"><span class="meal-slot-icon">${type.icon}</span><div><h3>${type.label}</h3><p>${meals.length ? `${meals.length} ${meals.length === 1 ? 'item' : 'items'}` : type.hint}</p></div><strong>${Math.round(mealTotals.calories)}<small>kcal</small></strong></div>
        <div class="meal-slot-macros"><span><b>${Math.round(mealTotals.protein_g)}g</b> Protein</span><span><b>${Math.round(mealTotals.carbs_g)}g</b> Carbs</span><span><b>${Math.round(mealTotals.fat_g)}g</b> Fat</span></div>
        <div class="meal-slot-entries">${entries}</div>
        <button class="meal-slot-add" type="button" data-open-log="meal" data-meal-type="${type.id}">＋ Add ${type.id === 'snack' ? 'snack' : 'food'}</button>`;
      board.appendChild(card);
    });

    const mealsByDate = data.recent_meals.reduce((groups, meal) => {
      const day = new Date(meal.eaten_at).toISOString().slice(0, 10);
      (groups[day] ||= []).push(meal);
      return groups;
    }, {});
    const pattern = document.getElementById('nutritionWeeklyPattern');
    pattern.replaceChildren();
    const maximum = Math.max(calorieTarget || 0, ...data.weekly_nutrition.map((day) => Number(day.calories)), 1);
    const loggedDays = data.weekly_nutrition.filter((day) => Number(day.calories) > 0);
    const weeklyMealCount = data.recent_meals.length;
    const averageCalories = loggedDays.length ? data.weekly_nutrition.reduce((sum, day) => sum + Number(day.calories), 0) / loggedDays.length : 0;
    const averageProtein = loggedDays.length ? data.weekly_nutrition.reduce((sum, day) => sum + Number(day.protein_g), 0) / loggedDays.length : 0;
    document.getElementById('weeklyPatternCalories').textContent = `${Math.round(averageCalories).toLocaleString()} kcal`;
    document.getElementById('weeklyPatternProtein').textContent = `${Math.round(averageProtein)}g`;
    document.getElementById('weeklyPatternMeals').textContent = weeklyMealCount;

    data.weekly_nutrition.forEach((day) => {
      const meals = mealsByDate[day.date] || [];
      const date = new Date(`${day.date}T00:00:00`);
      const isToday = day.date === new Date().toISOString().slice(0, 10);
      const calories = Number(day.calories);
      const mealTotals = Object.fromEntries(mealTypes.map((type) => [type.id, sumMealNutrition(meals.filter((meal) => meal.meal_type === type.id)).calories]));
      const segments = mealTypes.filter((type) => mealTotals[type.id] > 0).map((type) => `<i class="${type.id}" style="flex:${mealTotals[type.id]}" title="${type.label}: ${Math.round(mealTotals[type.id])} kcal"></i>`).join('');
      const column = document.createElement('div');
      column.className = `pattern-day${isToday ? ' today' : ''}${calories ? '' : ' empty'}`;
      column.setAttribute('aria-label', `${isToday ? 'Today' : date.toLocaleDateString([], { weekday: 'long' })}: ${Math.round(calories)} calories and ${Math.round(day.protein_g)} grams protein`);
      column.innerHTML = `
        <div class="pattern-value"><strong>${calories ? Math.round(calories).toLocaleString() : '—'}</strong><small>${calories ? 'kcal' : 'no logs'}</small></div>
        <div class="pattern-stack"><div class="pattern-fill" style="height:${Math.max(calories ? 7 : 0, Math.min(calories / maximum * 100, 100))}%">${segments}</div></div>
        <div class="pattern-day-label"><strong>${isToday ? 'Today' : date.toLocaleDateString([], { weekday: 'short' })}</strong><small>${Math.round(day.protein_g)}g P</small></div>`;
      pattern.appendChild(column);
    });
  }

  function renderWorkoutList(element, workouts, emptyText, includeDate = false) {
    element.replaceChildren();
    if (!workouts.length) {
      element.innerHTML = `<div class="workout-empty-state"><span class="workout-empty-icon" aria-hidden="true">↗</span><strong>No sessions here yet</strong><p>${escapeHtml(emptyText)} Your next one will show up here.</p><button class="secondary-button" type="button" data-open-log="workout">Log your first workout</button></div>`;
      return;
    }
    workouts.forEach((workout) => element.appendChild(makeWorkoutRow(workout, includeDate)));
  }

  function useWorkoutTemplate(template) {
    workoutForm.reset();
    workoutForm.elements.name.value = template.name;
    workoutForm.elements.started_at.value = localDateTimeValue();
    workoutForm.elements.notes.value = template.content.notes || '';
    exerciseRows.replaceChildren();
    template.content.exercises.forEach((exercise) => addExerciseRow(exercise));
    closeLogs();
    openLog('workout');
    showToast('Template loaded. Adjust it, then save your workout.');
  }

  function useMealPlanItem(meal) {
    mealForm.reset();
    resetMealSearch();
    mealForm.elements.name.value = meal.name;
    mealForm.elements.meal_type.value = meal.meal_type;
    mealForm.elements.eaten_at.value = localDateTimeValue();
    mealForm.elements.quantity.value = meal.quantity;
    mealForm.elements.unit.value = meal.unit;
    Object.entries(meal.nutrition).forEach(([name, value]) => {
      if (mealForm.elements[name]) mealForm.elements[name].value = value ?? 0;
    });
    closeLogs();
    openLog('meal');
    showToast('Meal loaded. Choose the time, then save it.');
  }

  async function deleteTemplate(template) {
    try {
      const response = await fetch(`/v1/templates/${encodeURIComponent(template.id)}`, { method: 'DELETE' });
      if (!response.ok) throw new Error(await readError(response));
      await refreshTemplates();
      showToast('Template deleted.');
      return true;
    } catch (error) {
      showToast(`Could not delete template: ${error.message}`);
      return false;
    }
  }

  confirmTemplateDelete.addEventListener('click', async () => {
    const template = templatePendingDeletion;
    if (!template) return;
    confirmTemplateDelete.disabled = true;
    try {
      if (await deleteTemplate(template)) closeDeleteConfirmation();
    } finally {
      confirmTemplateDelete.disabled = false;
    }
  });

  function renderWorkoutTemplates(templates) {
    const list = document.getElementById('workoutTemplateList');
    list.replaceChildren();
    if (!templates.length) {
      list.innerHTML = '<div class="workout-empty-state"><span class="workout-empty-icon" aria-hidden="true">＋</span><strong>Create your first routine</strong><p>Save a group of exercises once, then start future sessions in a tap.</p><button class="secondary-button" type="button" data-open-template="workout">Create a routine</button></div>';
      return;
    }
    templates.forEach((template) => {
      const exercises = template.content.exercises || [];
      const card = document.createElement('article');
      card.className = 'template-card workout-template-card';
      const exerciseList = exercises.slice(0, 4).map((exercise) => `<span><b>${escapeHtml(exercise.exercise_name)}</b></span>`).join('');
      card.innerHTML = `
        <div class="template-card-header"><span class="workout-template-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M6 8v8M3 10v4m15-6v8m3-6v4M6 12h12"/></svg></span><div><h3>${escapeHtml(template.name)}</h3><p>${exercises.length} ${exercises.length === 1 ? 'exercise' : 'exercises'} · ${escapeHtml(template.content.notes || 'Ready whenever you are')}</p></div></div>
        <div class="workout-template-exercises">${exerciseList}${exercises.length > 4 ? `<span class="more-exercises"><b>+${exercises.length - 4} more exercises</b></span>` : ''}</div>
        <div class="template-actions"><button class="primary-button" type="button">Start this workout <span>→</span></button><button class="delete-template" type="button" aria-label="Delete ${escapeHtml(template.name)}">Delete</button></div>`;
      card.querySelector('.primary-button').addEventListener('click', () => useWorkoutTemplate(template));
      card.querySelector('.delete-template').addEventListener('click', (event) => requestTemplateDeletion(template, event.currentTarget));
      list.appendChild(card);
    });
  }

  function renderMealPlanTemplates(templates) {
    const list = document.getElementById('mealPlanTemplateList');
    list.replaceChildren();
    if (!templates.length) {
      list.innerHTML = '<p class="empty-log">No meal plan templates yet. Create one to reuse a day of meals.</p>';
      return;
    }
    templates.forEach((template) => {
      const meals = template.content.meals || [];
      const calories = meals.reduce((sum, meal) => sum + Number(meal.nutrition?.calories || 0), 0);
      const card = document.createElement('article');
      card.className = 'template-card';
      card.innerHTML = `
        <div class="template-card-header"><div><h3>${escapeHtml(template.name)}</h3><p>${meals.length} ${meals.length === 1 ? 'meal' : 'meals'} · ${Math.round(calories).toLocaleString()} kcal</p></div></div>
        <div class="template-meals"></div>
        <div class="template-actions"><span></span><button class="delete-template" type="button">Delete plan</button></div>`;
      const mealList = card.querySelector('.template-meals');
      meals.forEach((meal) => {
        const item = document.createElement('div');
        item.className = 'template-meal';
        item.innerHTML = `<span><strong>${escapeHtml(meal.name)}</strong><small>${escapeHtml(meal.meal_type)} · ${Math.round(meal.nutrition.calories)} kcal</small></span><button class="secondary-button" type="button">Log meal</button>`;
        item.querySelector('button').addEventListener('click', () => useMealPlanItem(meal));
        mealList.appendChild(item);
      });
      card.querySelector('.delete-template').addEventListener('click', (event) => requestTemplateDeletion(template, event.currentTarget));
      list.appendChild(card);
    });
  }

  async function refreshTemplates() {
    try {
      const response = await fetch('/v1/templates');
      if (!response.ok) throw new Error(await readError(response));
      const templates = await response.json();
      renderWorkoutTemplates(templates.workouts);
      renderMealPlanTemplates(templates.meal_plans);
    } catch (error) {
      console.error('Unable to refresh templates', error);
    }
  }

  function renderDashboard(data) {
    const totals = data.totals;
    const calories = Math.round(totals.calories);
    const protein = Math.round(totals.protein_g);
    const carbs = Math.round(totals.carbs_g);
    const fat = Math.round(totals.fat_g);
    const target = data.target;
    const calorieTarget = target?.calorie_target ? Math.round(target.calorie_target) : null;
    const proteinTarget = target?.protein_target_g ? Math.round(target.protein_target_g) : null;
    const carbTarget = target?.carbs_target_g ? Math.round(target.carbs_target_g) : null;
    const fatTarget = target?.fat_target_g ? Math.round(target.fat_target_g) : null;
    renderNutritionPage(data, { calories: calorieTarget, protein: proteinTarget, carbs: carbTarget, fat: fatTarget });

    document.getElementById('todayCalories').textContent = calories.toLocaleString();
    document.getElementById('todayProtein').textContent = protein;
    document.getElementById('calorieTargetLabel').textContent = calorieTarget?.toLocaleString() || '—';
    document.getElementById('proteinTargetLabel').textContent = proteinTarget || '—';
    document.getElementById('calorieRemaining').textContent = calorieTarget ? `${Math.max(0, calorieTarget - calories).toLocaleString()} kcal left` : 'Set up your profile';
    document.getElementById('proteinRemaining').textContent = proteinTarget ? `${Math.max(0, proteinTarget - protein)}g left` : 'Set up your profile';
    const caloriePercent = percentage(calories, calorieTarget);
    const proteinPercent = percentage(protein, proteinTarget);
    const carbPercent = percentage(carbs, carbTarget);
    const fatPercent = percentage(fat, fatTarget);
    document.getElementById('calorieProgress').style.width = `${caloriePercent || 0}%`;
    document.getElementById('proteinProgress').style.width = `${proteinPercent || 0}%`;
    document.getElementById('calorieStatus').textContent = caloriePercent === null ? 'No target' : `${caloriePercent}%`;
    document.getElementById('proteinStatus').textContent = proteinPercent === null ? 'No target' : `${proteinPercent}%`;

    document.getElementById('macroProtein').textContent = `${protein} / ${proteinTarget ? `${proteinTarget}g` : '—'}`;
    document.getElementById('macroCarbs').textContent = `${carbs} / ${carbTarget ? `${carbTarget}g` : '—'}`;
    document.getElementById('macroFat').textContent = `${fat} / ${fatTarget ? `${fatTarget}g` : '—'}`;
    document.getElementById('macroProteinPercent').textContent = proteinPercent === null ? '—' : `${proteinPercent}%`;
    document.getElementById('macroCarbsPercent').textContent = carbPercent === null ? '—' : `${carbPercent}%`;
    document.getElementById('macroFatPercent').textContent = fatPercent === null ? '—' : `${fatPercent}%`;
    const knownMacroPercents = [proteinPercent, carbPercent, fatPercent].filter((value) => value !== null);
    const macroCompletion = knownMacroPercents.length ? Math.round(knownMacroPercents.reduce((sum, value) => sum + value, 0) / knownMacroPercents.length) : 0;
    document.getElementById('macroCompletion').textContent = knownMacroPercents.length ? `${macroCompletion}%` : '—';
    const macroDonut = document.getElementById('macroDonut');
    macroDonut.style.background = `conic-gradient(var(--green) 0 ${macroCompletion}%, #eff1eb ${macroCompletion}% 100%)`;
    macroDonut.setAttribute('aria-label', knownMacroPercents.length ? `${macroCompletion} percent of macros complete` : 'Macro targets not set');

    const displayName = data.profile?.display_name?.trim();
    document.getElementById('sidebarName').textContent = displayName || 'Local profile';
    document.getElementById('sidebarAvatar').textContent = displayName ? displayName.split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase() : 'FW';
    document.getElementById('dashboardGreeting').textContent = displayName ? `Hello, ${displayName}` : 'Your dashboard';
    document.getElementById('profilePrompt').hidden = Boolean(data.profile);

    document.getElementById('todayWorkoutCount').textContent = data.workouts.length;
    document.getElementById('weeklyWorkoutCount').textContent = `${data.weekly_workout_count} in 7 days`;
    document.getElementById('latestWorkoutName').textContent = data.workouts[0]?.name || 'Nothing logged today';
    renderWorkoutList(document.getElementById('todayWorkoutList'), data.workouts, 'No workouts logged today.');

    const latestWeight = data.latest_weight_kg;
    const goalWeight = data.profile?.goal_weight_kg || target?.weight_target_kg;
    document.getElementById('latestWeight').textContent = latestWeight ?? '—';
    document.getElementById('weightStatus').textContent = latestWeight ? 'Latest entry' : 'No measurement';
    document.getElementById('weightGoalLabel').textContent = goalWeight ? `Goal ${goalWeight} kg` : 'No goal weight set';
    document.getElementById('weightRemaining').textContent = latestWeight && goalWeight ? `${Math.abs(latestWeight - goalWeight).toFixed(1)} kg difference` : 'No goal comparison';

    const loggedDays = data.weekly_nutrition.filter((day) => Number(day.calories) > 0);
    const weeklyCalories = data.weekly_nutrition.reduce((sum, day) => sum + Number(day.calories), 0);
    document.getElementById('weeklyCalorieAverage').textContent = loggedDays.length ? Math.round(weeklyCalories / loggedDays.length).toLocaleString() : '0';
    document.getElementById('weeklyLoggedDays').textContent = `${loggedDays.length} logged ${loggedDays.length === 1 ? 'day' : 'days'}`;

    const chartMaximum = Math.max(calorieTarget || 0, ...data.weekly_nutrition.map((day) => Number(day.calories)), 1);
    const weeklyBars = document.getElementById('weeklyCalorieBars');
    weeklyBars.replaceChildren();
    data.weekly_nutrition.forEach((day) => {
      const date = new Date(`${day.date}T00:00:00`);
      const item = document.createElement('div');
      if (day.date === new Date().toISOString().slice(0, 10)) item.className = 'active';
      const value = Math.round(day.calories);
      item.innerHTML = `<span style="--h:${value / chartMaximum * 100}%" ${value ? `data-value="${value.toLocaleString()}"` : ''}></span><label>${date.toLocaleDateString([], { weekday: 'short' })}</label>`;
      weeklyBars.appendChild(item);
    });

    renderMealList(document.getElementById('mealList'), data.meals, 'No meals logged today.');

    document.getElementById('workoutWeeklyCount').textContent = data.weekly_workout_count;
    document.getElementById('workoutWeeklyVolume').textContent = `${Math.round(data.weekly_volume_kg).toLocaleString()} kg`;
    document.getElementById('workoutWeeklyTime').textContent = formatDuration(data.weekly_training_seconds);
    const weeklyWorkoutCount = Number(data.weekly_workout_count || 0);
    const weekTitle = document.getElementById('workoutWeekTitle');
    const weekMessage = document.getElementById('workoutWeekMessage');
    if (weeklyWorkoutCount === 0) {
      weekTitle.textContent = 'Make this session count.';
      weekMessage.textContent = 'Log a workout to start building your weekly rhythm.';
    } else if (weeklyWorkoutCount === 1) {
      weekTitle.textContent = 'A strong start.';
      weekMessage.textContent = 'One session is in the books. Keep the rhythm going when you are ready.';
    } else if (weeklyWorkoutCount < 4) {
      weekTitle.textContent = 'Momentum is building.';
      weekMessage.textContent = `${weeklyWorkoutCount} sessions this week. Your consistency is taking shape.`;
    } else {
      weekTitle.textContent = 'You are on a roll.';
      weekMessage.textContent = `${weeklyWorkoutCount} sessions completed this week. Make recovery part of the plan.`;
    }
    renderWorkoutList(document.getElementById('workoutHistoryList'), data.recent_workouts, 'No workouts logged yet.', true);

    document.getElementById('contextCalories').textContent = calories.toLocaleString();
    document.getElementById('contextCalorieTarget').textContent = calorieTarget ? `of ${calorieTarget.toLocaleString()} kcal` : 'No calorie target';
    document.getElementById('contextCalorieRing').style.background = `conic-gradient(var(--coral) 0 ${caloriePercent || 0}%, #ebeee6 ${caloriePercent || 0}% 100%)`;
    document.getElementById('contextProtein').textContent = `${protein}g`;
    document.getElementById('contextCarbs').textContent = `${carbs}g`;
    document.getElementById('contextFat').textContent = `${fat}g`;
    document.getElementById('contextMeals').textContent = data.meals.length;
    document.getElementById('contextWorkoutCount').textContent = `${data.workouts.length} ${data.workouts.length === 1 ? 'workout' : 'workouts'}`;
    const contextEntries = document.getElementById('contextRecentEntries');
    contextEntries.replaceChildren();
    [...data.meals.slice(0, 2).map((meal) => makeMealRow(meal)), ...data.workouts.slice(0, 2).map((workout) => makeWorkoutRow(workout))].forEach((entry) => contextEntries.appendChild(entry));
    if (!contextEntries.children.length) contextEntries.innerHTML = '<p class="empty-log">No entries yet today.</p>';
    document.getElementById('contextTipText').textContent = !data.profile
      ? 'Add a profile to calculate calorie and macro targets.'
      : !data.meals.length && !data.workouts.length
        ? 'Your targets are ready. Log a meal or workout to add live context.'
        : `${data.meals.length} meals and ${data.workouts.length} workouts are logged today.`;

    const insight = document.getElementById('dashboardInsight');
    insight.innerHTML = !data.profile
      ? '<span>FitWhiz setup</span><strong>Add your profile</strong><p>Calculate personal calorie and macro targets before reviewing daily progress.</p>'
      : !data.meals.length && !data.workouts.length
        ? '<span>FitWhiz status</span><strong>Your targets are ready</strong><p>Log your first meal or workout to begin filling the dashboard.</p>'
        : `<span>FitWhiz status</span><strong>${data.meals.length + data.workouts.length} entries logged today</strong><p>This dashboard reflects only data currently saved in FitWhiz.</p>`;
  }

  async function refreshDashboard() {
    try {
      const response = await fetch('/v1/dashboard');
      if (!response.ok) throw new Error(await readError(response));
      renderDashboard(await response.json());
    } catch (error) {
      console.error('Unable to refresh dashboard', error);
    }
  }

  document.getElementById('addExercise').addEventListener('click', () => addExerciseRow());
  document.getElementById('addTemplateExercise').addEventListener('click', () => addExerciseRow({}, templateExerciseRows));
  document.getElementById('addMealPlanItem').addEventListener('click', () => addMealPlanRow());

  mealForm.elements.eaten_at.value = localDateTimeValue();
  workoutForm.elements.started_at.value = localDateTimeValue();
  const resetMealSearch = setupFoodSearch();
  addExerciseRow();
  addExerciseRow({}, templateExerciseRows);
  addMealPlanRow();

  mealForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(mealForm));
    const payload = {
      name: values.name, meal_type: values.meal_type, quantity: Number(values.quantity), unit: values.unit,
      eaten_at: new Date(values.eaten_at).toISOString(),
      nutrition: ['calories', 'protein_g', 'carbs_g', 'fat_g'].reduce((result, key) => ({ ...result, [key]: Number(values[key]) }), {}),
    };
    try {
      const response = await fetch('/v1/meals', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(await readError(response));
      mealForm.reset();
      resetMealSearch();
      mealForm.elements.eaten_at.value = localDateTimeValue();
      closeLogs(); await refreshDashboard(); showToast('Meal saved.');
    } catch (error) { showToast(`Could not save meal: ${error.message}`); }
  });

  workoutForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(workoutForm);
    const exercises = readExercises(exerciseRows);
    const payload = { name: form.get('name'), started_at: new Date(form.get('started_at')).toISOString(), notes: form.get('notes') || null, exercises };
    try {
      const response = await fetch('/v1/workouts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(await readError(response));
      workoutForm.reset(); workoutForm.elements.started_at.value = localDateTimeValue();
      exerciseRows.replaceChildren(); addExerciseRow();
      closeLogs(); await refreshDashboard(); showToast('Workout saved.');
    } catch (error) { showToast(`Could not save workout: ${error.message}`); }
  });

  workoutTemplateForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(workoutTemplateForm);
    const payload = {
      name: form.get('name'),
      notes: form.get('notes') || null,
      exercises: readExercises(templateExerciseRows),
    };
    try {
      const response = await fetch('/v1/templates/workouts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(await readError(response));
      workoutTemplateForm.reset();
      templateExerciseRows.replaceChildren(); addExerciseRow({}, templateExerciseRows);
      closeLogs(); await refreshTemplates(); showToast('Workout template saved.');
    } catch (error) { showToast(`Could not save template: ${error.message}`); }
  });

  mealPlanTemplateForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = new FormData(mealPlanTemplateForm);
    const payload = {
      name: form.get('name'),
      notes: form.get('notes') || null,
      meals: readMealPlanItems(),
    };
    try {
      const response = await fetch('/v1/templates/meal-plans', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(await readError(response));
      mealPlanTemplateForm.reset();
      mealPlanRows.replaceChildren(); addMealPlanRow();
      closeLogs(); await refreshTemplates(); showToast('Meal plan saved.');
    } catch (error) { showToast(`Could not save meal plan: ${error.message}`); }
  });

  restoreSession();
  loadProfile();
  refreshDashboard();
  refreshTemplates();
})();
