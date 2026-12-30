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
  const voiceLanguage = document.getElementById('chatbot-voice-language');
  const voiceStatus = document.getElementById('chatbot-voice-status');
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  let isListening = false;

  const greetings = /^(hi+|hello+|hey+|hiya|good morning|good afternoon|good evening|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ|ಹಾಯ್|ಹಲೋ)[.!?,\s]*$/iu;

  const responses = [
    {
      match: /\b(otp|verification code|verify email|email verification)\b/,
      kannadaMatch: /ಒಟಿಪಿ|ಓಟಿಪಿ|ಪರಿಶೀಲನೆ|ಇಮೇಲ್/u,
      text: 'During signup, enter your email and choose Send OTP. Enter the 6-digit code from your inbox and choose Verify OTP. The code expires after 10 minutes; check spam if it does not arrive.',
      kannadaText: 'ನೋಂದಣಿ ಸಮಯದಲ್ಲಿ ನಿಮ್ಮ ಇಮೇಲ್ ನಮೂದಿಸಿ ಮತ್ತು Send OTP ಆಯ್ಕೆಮಾಡಿ. ಇಮೇಲ್‌ಗೆ ಬಂದ 6 ಅಂಕಿಯ ಕೋಡ್ ನಮೂದಿಸಿ Verify OTP ಒತ್ತಿ. ಕೋಡ್ 10 ನಿಮಿಷಗಳಲ್ಲಿ ಅವಧಿ ಮುಗಿಯುತ್ತದೆ; ಸಿಗದಿದ್ದರೆ ಸ್ಪ್ಯಾಮ್ ಫೋಲ್ಡರ್ ಪರಿಶೀಲಿಸಿ.',
      link: ['Register', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(register|registration|sign ?up|create account)\b/,
      kannadaMatch: /ನೋಂದಣಿ|ಖಾತೆ ತೆರೆಯ|ಸೈನ್ ಅಪ್/u,
      text: 'Choose Register, select Donor or Organization, fill in your details, verify your email with the OTP, then complete registration. Organizations can provide their profile and acceptance capabilities during signup.',
      kannadaText: 'Register ಆಯ್ಕೆಮಾಡಿ, Donor ಅಥವಾ Organization ಆರಿಸಿ, ವಿವರಗಳನ್ನು ಭರ್ತಿ ಮಾಡಿ, OTP ಮೂಲಕ ಇಮೇಲ್ ಪರಿಶೀಲಿಸಿ ನೋಂದಣಿ ಪೂರ್ಣಗೊಳಿಸಿ. ಸಂಸ್ಥೆಗಳು ಸೈನ್ ಅಪ್ ಸಮಯದಲ್ಲಿ ತಮ್ಮ ಪ್ರೊಫೈಲ್ ಮತ್ತು ಸ್ವೀಕರಿಸುವ ದೇಣಿಗೆಗಳ ವಿವರಗಳನ್ನು ನೀಡಬಹುದು.',
      link: ['Start registration', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(login|log in|sign ?in|password|forgot)\b/,
      kannadaMatch: /ಲಾಗಿನ್|ಪ್ರವೇಶ|ಗುಪ್ತಪದ|ಪಾಸ್.?ವರ್ಡ್/u,
      text: 'Choose Login and enter the email address and password you registered with. If you forgot your password, use the Forgot Password link on the login page.',
      kannadaText: 'Login ಆಯ್ಕೆಮಾಡಿ ಮತ್ತು ನೋಂದಣಿ ಮಾಡಿದ ಇಮೇಲ್ ವಿಳಾಸ ಹಾಗೂ ಪಾಸ್‌ವರ್ಡ್ ನಮೂದಿಸಿ. ಪಾಸ್‌ವರ್ಡ್ ಮರೆತಿದ್ದರೆ ಲಾಗಿನ್ ಪುಟದಲ್ಲಿರುವ Forgot Password ಲಿಂಕ್ ಬಳಸಿ.',
      link: ['Go to login', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(organization|organisations?|ngo|orphanage|recycler|shelter)\b/,
      kannadaMatch: /ಸಂಸ್ಥೆ|ಎನ್.?ಜಿಒ|ಅನಾಥಾಶ್ರಮ|ಮರುಬಳಕೆ ಘಟಕ/u,
      text: 'Select Organization during signup and complete your organization profile. An admin reviews organization accounts before they can accept pickup requests.',
      kannadaText: 'ಸೈನ್ ಅಪ್ ಮಾಡುವಾಗ Organization ಆಯ್ಕೆಮಾಡಿ ಮತ್ತು ಸಂಸ್ಥೆಯ ಪ್ರೊಫೈಲ್ ಪೂರ್ಣಗೊಳಿಸಿ. ಪಿಕಪ್ ವಿನಂತಿಗಳನ್ನು ಸ್ವೀಕರಿಸುವ ಮೊದಲು ನಿರ್ವಾಹಕರು ಸಂಸ್ಥೆಯ ಖಾತೆಯನ್ನು ಪರಿಶೀಲಿಸುತ್ತಾರೆ.',
      link: ['Register an organization', chatbot.dataset.organizationRegisterUrl]
    },
    {
      match: /\b(donat|surplus|give food|give clothes|post item)\b/,
      kannadaMatch: /ದಾನ|ದೇಣಿಗೆ|ಹಂಚಿ|ಆಹಾರ ನೀಡ|ಬಟ್ಟೆ ನೀಡ/u,
      text: 'Register or log in as a donor, then choose New Donation. Add the item details and pickup location. Food listings require a photo and pickup deadline; clothes can be marked reusable or for recycling.',
      kannadaText: 'ದಾನಿಯಾಗಿ ನೋಂದಣಿ ಮಾಡಿ ಅಥವಾ ಲಾಗಿನ್ ಆಗಿ, ನಂತರ New Donation ಆಯ್ಕೆಮಾಡಿ. ವಸ್ತುವಿನ ವಿವರಗಳು ಮತ್ತು ಪಿಕಪ್ ಸ್ಥಳ ಸೇರಿಸಿ. ಆಹಾರದ ದೇಣಿಗೆಗೆ ಚಿತ್ರ ಮತ್ತು ಪಿಕಪ್ ಗಡುವು ಬೇಕು; ಬಟ್ಟೆಗಳನ್ನು ಮರುಬಳಕೆ ಅಥವಾ ರಿಸೈಕ್ಲಿಂಗ್‌ಗೆ ಗುರುತಿಸಬಹುದು.',
      link: ['Register as a donor', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(pickup|pick up|collect|collection|tracking|history|status)\b/,
      kannadaMatch: /ಪಿಕಪ್|ಸಂಗ್ರಹ|ತೆಗೆದುಕೊಂಡು|ಹಸ್ತಾಂತರ|ಸ್ಥಿತಿ|ಇತಿಹಾಸ/u,
      text: 'Organizations can accept nearby matching donations and schedule a pickup. The handover is confirmed with a pickup OTP. Log in to view your dashboard and donation history.',
      kannadaText: 'ಸಂಸ್ಥೆಗಳು ಹತ್ತಿರದ ಹೊಂದಾಣಿಕೆಯ ದೇಣಿಗೆಗಳನ್ನು ಸ್ವೀಕರಿಸಿ ಪಿಕಪ್ ನಿಗದಿಪಡಿಸಬಹುದು. ವಸ್ತು ಹಸ್ತಾಂತರವನ್ನು ಪಿಕಪ್ OTP ಮೂಲಕ ಖಚಿತಪಡಿಸಲಾಗುತ್ತದೆ. ನಿಮ್ಮ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್ ಮತ್ತು ದೇಣಿಗೆ ಇತಿಹಾಸ ನೋಡಲು ಲಾಗಿನ್ ಆಗಿ.',
      link: ['Log in', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(donor of the month|top donor|monthly donor|leaderboard|ranking)\b/,
      kannadaMatch: /ತಿಂಗಳ ದಾನಿ|ತಿಂಗಳ ದೇಣಿಗೆ|ಅತ್ಯುತ್ತಮ ದಾನಿ/u,
      text: 'The Donor of the Month is the donor with the most completed pickups during the current month. You can see the current recognition on the home page.',
      kannadaText: 'ಪ್ರಸ್ತುತ ತಿಂಗಳಲ್ಲಿ ಹೆಚ್ಚು ಪೂರ್ಣಗೊಂಡ ಪಿಕಪ್‌ಗಳನ್ನು ಮಾಡಿದ ದಾನಿಗೆ Donor of the Month ಗೌರವ ನೀಡಲಾಗುತ್ತದೆ. ಈ ತಿಂಗಳ ಗೌರವಿತ ದಾನಿಯನ್ನು ಮುಖಪುಟದಲ್ಲಿ ನೋಡಬಹುದು.',
      link: null
    },
    {
      match: /\b(certificate|certificates|impact record)\b/,
      kannadaMatch: /ಪ್ರಮಾಣಪತ್ರ|ಪ್ರಭಾವ ಪತ್ರ/u,
      text: 'After a pickup is completed and verified, donors can open that donation from their dashboard and choose Certificate to view or print its impact certificate.',
      kannadaText: 'ಪಿಕಪ್ ಪೂರ್ಣಗೊಂಡು ಪರಿಶೀಲನೆಯಾದ ನಂತರ, ದಾನಿಗಳು ತಮ್ಮ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ನಿಂದ ಆ ದೇಣಿಗೆಯನ್ನು ತೆರೆಯಿ Certificate ಆಯ್ಕೆಮಾಡಿ ಪ್ರಭಾವ ಪ್ರಮಾಣಪತ್ರವನ್ನು ನೋಡಬಹುದು ಅಥವಾ ಮುದ್ರಿಸಬಹುದು.',
      link: ['Log in', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(report|complaint|feedback|issue)\b/,
      kannadaMatch: /ದೂರು|ಅಭಿಪ್ರಾಯ|ಸಮಸ್ಯೆ/u,
      text: 'Log in, open the profile menu, and choose Report / Feedback to send an issue or suggestion to the admin team.',
      kannadaText: 'ಲಾಗಿನ್ ಆಗಿ, ಪ್ರೊಫೈಲ್ ಮೆನು ತೆರೆಯಿ ಮತ್ತು ನಿರ್ವಾಹಕರಿಗೆ ಸಮಸ್ಯೆ ಅಥವಾ ಸಲಹೆ ಕಳುಹಿಸಲು Report / Feedback ಆಯ್ಕೆಮಾಡಿ.',
      link: ['Log in', chatbot.dataset.loginUrl]
    },
    {
      match: /\b(match|nearby|nearest|find organizations|find ngo)\b/,
      kannadaMatch: /ಹತ್ತಿರದ ಸಂಸ್ಥೆ|ಸಂಸ್ಥೆ ಹುಡುಕಿ|ಹೊಂದಾಣಿಕೆ/u,
      text: 'When you post a donation, Share & Reuse finds nearby eligible organizations based on location and the item category. Donors can also use Match on an available donation to see nearby organizations.',
      kannadaText: 'ನೀವು ದೇಣಿಗೆ ಪ್ರಕಟಿಸಿದಾಗ, ಸ್ಥಳ ಮತ್ತು ವಸ್ತುವಿನ ವಿಭಾಗದ ಆಧಾರದ ಮೇಲೆ ಹತ್ತಿರದ ಅರ್ಹ ಸಂಸ್ಥೆಗಳನ್ನು Share & Reuse ಹುಡುಕುತ್ತದೆ. ಲಭ್ಯವಿರುವ ದೇಣಿಗೆಯಲ್ಲಿ Match ಆಯ್ಕೆಮಾಡಿ ಹತ್ತಿರದ ಸಂಸ್ಥೆಗಳನ್ನು ನೋಡಬಹುದು.',
      link: ['Register as a donor', chatbot.dataset.registerUrl]
    },
    {
      match: /\b(food|clothes|clothing|fabric|recycl)\b/,
      kannadaMatch: /ಆಹಾರ|ಬಟ್ಟೆ|ವಸ್ತ್ರ|ಮರುಬಳಕೆ|ರಿಸೈಕಲ್/u,
      text: 'Share & Reuse connects surplus food with local organizations and routes reusable clothes to community groups. Damaged fabric can be directed to textile recyclers.',
      kannadaText: 'Share & Reuse ಹೆಚ್ಚುವರಿ ಆಹಾರವನ್ನು ಸ್ಥಳೀಯ ಸಂಸ್ಥೆಗಳೊಂದಿಗೆ ಹಂಚುತ್ತದೆ ಮತ್ತು ಮರುಬಳಕೆ ಮಾಡಬಹುದಾದ ಬಟ್ಟೆಗಳನ್ನು ಸಮುದಾಯ ಗುಂಪುಗಳಿಗೆ ತಲುಪಿಸುತ್ತದೆ. ಹಾನಿಗೊಂಡ ಬಟ್ಟೆಗಳನ್ನು ಜವಳಿ ರಿಸೈಕ್ಲಿಂಗ್ ಘಟಕಗಳಿಗೆ ಕಳುಹಿಸಬಹುದು.',
      link: null
    },
    {
      match: /\b(about|website|what is|how does|how it works|help|support)\b/,
      kannadaMatch: /ಏನು|ಹೇಗೆ|ಸಹಾಯ|ವೆಬ್.?ಸೈಟ್|ಶೇರ್.?ಅಂಡ್.?ರೀಯೂಸ್/u,
      text: 'Share & Reuse helps donors share surplus food and clothing with nearby NGOs, shelters, and textile recyclers. Donations are matched by location and category.',
      kannadaText: 'Share & Reuse ದಾನಿಗಳು ಹೆಚ್ಚುವರಿ ಆಹಾರ ಮತ್ತು ಬಟ್ಟೆಗಳನ್ನು ಹತ್ತಿರದ NGOಗಳು, ಆಶ್ರಯ ಕೇಂದ್ರಗಳು ಮತ್ತು ಜವಳಿ ರಿಸೈಕ್ಲಿಂಗ್ ಘಟಕಗಳೊಂದಿಗೆ ಹಂಚಿಕೊಳ್ಳಲು ಸಹಾಯ ಮಾಡುತ್ತದೆ. ಸ್ಥಳ ಮತ್ತು ವಿಭಾಗದ ಆಧಾರದ ಮೇಲೆ ದೇಣಿಗೆಗಳನ್ನು ಹೊಂದಿಸಲಾಗುತ್ತದೆ.',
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
    if (greetings.test(normalized)) {
      return {
        text: /[\u0C80-\u0CFF]/u.test(normalized)
          ? 'ನಮಸ್ಕಾರ! ನಾನು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಬಹುದು?'
          : 'Hello! How can I help you?',
        link: null
      };
    }

    const hasKannada = /[\u0C80-\u0CFF]/u.test(normalized);
    const response = responses.find((item) =>
      item.match.test(normalized)
      || (item.kannadaMatch && item.kannadaMatch.test(normalized))
    );
    if (response) {
      return {
        text: hasKannada ? response.kannadaText : response.text,
        link: response.link && [
          hasKannada ? response.kannadaLink || response.link[0] : response.link[0],
          response.link[1]
        ]
      };
    }

    return {
      text: hasKannada
        ? 'ನಿಮಗೆ Share & Reuse ಬಗ್ಗೆ ಏನು ತಿಳಿದುಕೊಳ್ಳಬೇಕು? ದೇಣಿಗೆ, ನೋಂದಣಿ, ಇಮೇಲ್ ಪರಿಶೀಲನೆ ಅಥವಾ ಪಿಕಪ್ ಕುರಿತು ಕೇಳಿ; ಸಹಾಯ ಮಾಡಲು ಪ್ರಯತ್ನಿಸುತ್ತೇನೆ.'
        : 'I’m here to help with Share & Reuse. Tell me what you’re trying to do—donate an item, join as an organization, verify your email, or arrange a pickup—and I’ll guide you.',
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
    utterance.lang = /[\u0C80-\u0CFF]/u.test(text) ? 'kn-IN' : 'en-IN';
    window.speechSynthesis.speak(utterance);
  }

  if (!SpeechRecognition) {
    voiceButton.disabled = true;
    voiceButton.title = 'Voice input is not supported in this browser.';
    voiceStatus.textContent = 'Voice input is not supported in this browser. You can type questions.';
  } else {
    voiceStatus.textContent = 'Voice recognition is handled by your browser and may use its speech service.';
    recognition = new SpeechRecognition();
    recognition.lang = voiceLanguage.value;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    voiceLanguage.addEventListener('change', function () {
      recognition.lang = voiceLanguage.value;
    });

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
