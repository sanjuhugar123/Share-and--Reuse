document.addEventListener('DOMContentLoaded', function () {
  const chatbot = document.getElementById('site-chatbot');
  if (!chatbot) return;

  const toggleButton = document.getElementById('chatbot-toggle');
  const closeButton = document.getElementById('chatbot-close');
  const panel = document.getElementById('chatbot-panel');
  const messages = document.getElementById('chatbot-messages');
  const form = document.getElementById('chatbot-form');
  const input = document.getElementById('chatbot-input');
  const voiceButton = document.getElementById('chatbot-voice');
  const voiceStatus = document.getElementById('chatbot-voice-status');
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let isListening = false;

  const responses = [
    {
      match: /\b(otp|verification code|verify email|email verification)\b/,
      text: 'During signup, enter your email and choose Send OTP. Enter the 6-digit code from your inbox and choose Verify OTP. The code expires after 10 minutes; check spam if it does not arrive.',
      link: ['Register', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(register|registration|sign ?up|create account)\b/,
      text: 'Choose Register, select Donor or Organization, fill in your details, verify your email with the OTP, then complete registration. Organizations can provide their profile and acceptance capabilities during signup.',
      link: ['Start registration', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(login|log in|sign ?in|password|forgot)\b/,
      text: 'Choose Login and enter the email address and password you registered with. If you forgot your password, use the Forgot Password link on the login page.',
      link: ['Go to login', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(organization|organisations?|ngo|orphanage|recycler|shelter)\b/,
      text: 'Select Organization during signup and complete your organization profile. An admin reviews organization accounts before they can accept pickup requests.',
      link: ['Register an organization', chatbot.dataset.organizationRegisterUrl]
    },
    {
      match: /\b(donat|surplus|give food|give clothes|post item)\b/,
      text: 'Register or log in as a donor, then choose New Donation. Add the item details and pickup location. Food listings require a photo and pickup deadline; clothes can be marked reusable or for recycling.',
      link: ['Register as a donor', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(pickup|pick up|collect|collection|tracking|history|status)\b/,
      text: 'Organizations can accept nearby matching donations and schedule a pickup. The handover is confirmed with a pickup OTP. Log in to view your dashboard and donation history.',
      link: ['Log in', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(food|clothes|clothing|fabric|recycl)\b/,
      text: 'Share & Reuse connects surplus food with local organizations and routes reusable clothes to community groups. Damaged fabric can be directed to textile recyclers.',
      link: null
    },
    {
      match: /\b(about|website|what is|how does|how it works|help|support)\b/,
      text: 'Share & Reuse helps donors share surplus food and clothing with nearby NGOs, shelters, and textile recyclers. Donations are matched by location and category.',
      link: null
    }
  ];

  function setOpen(isOpen) {
    panel.hidden = !isOpen;
    toggleButton.setAttribute('aria-expanded', String(isOpen));
    if (isOpen) input.focus();
    else toggleButton.focus();
  }

  function addMessage(text, sender, link) {
    const message = document.createElement('div');
    message.className = `chatbot-message chatbot-message-${sender}`;

    const messageText = document.createElement('div');
    messageText.textContent = text;
    message.appendChild(messageText);

    if (link && link[1]) {
      const anchor = document.createElement('a');
      anchor.className = 'chatbot-message-link';
      anchor.href = link[1];
      anchor.textContent = link[0];
      message.appendChild(anchor);
    }

    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
  }

  function answerQuestion(question) {
    const normalized = question.toLowerCase().replace(/\s+/g, ' ').trim();
    const response = responses.find((item) => item.match.test(normalized));
    return response || {
      text: 'I can help with registering, logging in, email OTP, donating, organizations, and pickups. Try asking about one of these topics.',
      link: null
    };
  }

  function ask(question) {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion) return null;

    addMessage(trimmedQuestion, 'user');
    const response = answerQuestion(trimmedQuestion);
    addMessage(response.text, 'bot', response.link);
    return response;
  }

  function speakAnswer(text) {
    if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'en-IN';
    window.speechSynthesis.speak(utterance);
  }

  if (!SpeechRecognition) {
    voiceButton.disabled = true;
    voiceButton.title = 'Voice input is not supported in this browser.';
    voiceStatus.textContent = 'Voice input is not supported in this browser. You can type questions.';
  } else {
    voiceStatus.textContent = 'Voice recognition is handled by your browser and may use its speech service.';
    recognition = new SpeechRecognition();
    recognition.lang = 'en-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.addEventListener('start', function () {
      isListening = true;
      voiceButton.setAttribute('aria-pressed', 'true');
      voiceButton.setAttribute('aria-label', 'Stop voice input');
      voiceButton.title = 'Stop voice input';
      voiceStatus.textContent = 'Listening... Speak your question.';
    });

    recognition.addEventListener('result', function (event) {
      const transcript = event.results[0][0].transcript.trim();
      input.value = transcript;
      const response = ask(transcript);
      if (response) speakAnswer(response.text);
      input.value = '';
      voiceStatus.textContent = transcript ? `Heard: ${transcript}` : 'No speech was detected.';
    });

    recognition.addEventListener('error', function (event) {
      const errors = {
        'not-allowed': 'Allow microphone access in your browser to use voice chat.',
        'no-speech': 'No speech was detected. Try speaking again.',
        'network': 'Voice recognition needs an internet connection.'
      };
      voiceStatus.textContent = errors[event.error] || 'Voice input failed. You can type your question instead.';
    });

    recognition.addEventListener('end', function () {
      isListening = false;
      voiceButton.setAttribute('aria-pressed', 'false');
      voiceButton.setAttribute('aria-label', 'Ask using your voice');
      voiceButton.title = 'Ask using your voice';
    });

    voiceButton.addEventListener('click', function () {
      if (isListening) {
        recognition.stop();
        return;
      }

      try {
        recognition.start();
      } catch (error) {
        voiceStatus.textContent = 'Voice input could not start. Check microphone permission and try again.';
      }
    });
  }

  toggleButton.addEventListener('click', function () {
    setOpen(panel.hidden);
  });
  closeButton.addEventListener('click', function () {
    setOpen(false);
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !panel.hidden) setOpen(false);
  });
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    ask(input.value);
    input.value = '';
    input.focus();
  });
  messages.querySelectorAll('[data-question]').forEach((button) => {
    button.addEventListener('click', function () {
      ask(button.dataset.question);
    });
  });
});
