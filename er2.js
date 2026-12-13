// Configure the shared BluPe application for the single ER 2 method.
window.yamApplication = {
  showPendingRobots: false,
  sessionReady(session, context) {
    const { $ } = context;
    const provider = $('provider');
    for (const option of provider.options) {
      option.hidden = option.disabled = option.value !== 'gemini_er2';
    }
    provider.value = 'gemini_er2';
    $('openCodexInstructions').hidden = true;
    $('openSubscriptionInstructions').hidden = true;
    $('systemPromptSettings').hidden = true;
    $('runnerName').autocomplete = 'name';
    $('email').required = true;
    $('emailRunVideo').checked = false;
    document.querySelector('.runVideoEmailSetting').hidden = true;
    if (session.read_only) $('simulationNotice').textContent = 'Read-only preview · robot runs are disabled';
    document.title = 'BluPe · Gemini Robotics ER 2';
  },

  configuredProviderChanged(config, { $ }) {
    if (!config.endpoint_model) return;
    if (config.needs_key) {
      $('providerFields').hidden = false;
      $('apiKey').required = true;
      $('apiKeyLabel').textContent = 'Gemini Developer API key';
      $('apiKeyCreditProvider').textContent = 'Gemini';
      $('apiKeyCreate').href = 'https://aistudio.google.com/apikey';
      $('apiKeyBilling').href = 'https://ai.google.dev/gemini-api/docs/billing';
    }
  }
};
