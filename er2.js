const blockIntoBox = 'Put the block in the box.';

// Configure the shared BluPe application for the single ER 2 method.
window.yamApplication = {
  showPendingRobots: false,
  sampleConversation() {
    return [
      ['Task and camera frames', blockIntoBox + ' The block is beside an open box.'],
      ['Gemini Robotics ER 2', 'move_to: approach the block with the gripper open.'],
      ['Fresh frames and settled state', 'The gripper has reached the approach pose.'],
      ['Gemini Robotics ER 2', 'Use successive move_to calls to lower, close the gripper and lift. Check the resulting state after each move.'],
      ['Fresh frames and settled state', 'The block is still in the gripper and the box opening is clear.'],
      ['Gemini Robotics ER 2', 'Transfer the block over the box, lower it, open the gripper and withdraw. Each move waits for settled feedback.'],
      ['Fresh frames and settled state', 'The block is inside the box and the gripper is clear.'],
      ['Gemini Robotics ER 2', 'done: The block is in the box.'],
    ].map(([speaker, message], index) => ({
      id: index + 1,
      kind: index % 2 ? 'model_response' : 'model_request',
      speaker,
      message
    }));
  },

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

{
  const actions = document.getElementById('er2ExampleActions');
  const form = document.getElementById('runForm');
  const prompt = document.getElementById('prompt');
  const canFill = () => !prompt.disabled && !prompt.readOnly && !form.classList.contains('runActive');
  const buttons = [
    ['Block into box', blockIntoBox],
    ['Lift and set down', 'Lift the block slightly, then set it back down in the same spot.'],
  ].map(([label, task]) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.addEventListener('click', () => {
      if (!canFill()) return;
      prompt.value = task;
      prompt.dispatchEvent(new Event('input', {bubbles: true}));
      prompt.focus();
    });
    actions.append(button);
    return button;
  });
  const update = () => {
    for (const button of buttons) button.disabled = !canFill();
  };
  const observer = new MutationObserver(update);
  observer.observe(form, {attributeFilter: ['class']});
  observer.observe(prompt, {attributeFilter: ['disabled', 'readonly']});
  update();
}
