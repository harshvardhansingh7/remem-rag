// Configuration — points to the remem-cached backend
const API_URL = "http://127.0.0.1:8000/ask";

// DOM Elements
const questionInput = document.getElementById('question');
const chatContainer = document.getElementById('chat');
const sendBtn = document.getElementById('sendBtn');
const typingIndicator = document.getElementById('typingIndicator');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    // Focus on input
    questionInput.focus();
    
    // Add event listeners
    questionInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            ask();
        }
    });
    
    // Add input animation
    questionInput.addEventListener('focus', () => {
        questionInput.parentElement.classList.add('focused');
    });
    
    questionInput.addEventListener('blur', () => {
        questionInput.parentElement.classList.remove('focused');
    });
    
    // Initialize animation for welcome message
    const welcomeMessage = document.querySelector('.welcome-message');
    if (welcomeMessage) {
        welcomeMessage.style.animationDelay = '0.2s';
    }
});

// Insert question from quick questions
function insertQuestion(question) {
    questionInput.value = question;
    questionInput.focus();
    
    // Add animation effect
    questionInput.style.transform = 'scale(1.02)';
    setTimeout(() => {
        questionInput.style.transform = 'scale(1)';
    }, 200);
}

// Main ask function
async function ask() {
    const question = questionInput.value.trim();
    
    if (!question) {
        // Add shake animation to input
        questionInput.style.animation = 'shake 0.5s';
        setTimeout(() => {
            questionInput.style.animation = '';
        }, 500);
        return;
    }
    
    // Clear input
    questionInput.value = '';
    
    // Add user message
    addMessage(question, 'user');
    
    // Show typing indicator
    showTypingIndicator();
    
    // Disable send button
    sendBtn.disabled = true;
    sendBtn.style.opacity = '0.7';
    
    try {
        // Call API
        const res = await fetch(API_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question })
        });

        if (!res.ok) {
            throw new Error(`Server returned HTTP ${res.status}`);
        }

        const data = await res.json();
        console.log('[Remem]', data.cache_status, '| similarity:', data.similarity_score, '|', data.reason);

        // Guarantee answer is always a non-empty string before rendering
        const answer = (typeof data.answer === 'string' && data.answer.trim())
            ? data.answer
            : (data.error ? `Error: ${data.error}` : "I apologize, but I couldn't process your request.");

        // Remove typing indicator
        hideTypingIndicator();

        // Add bot response
        setTimeout(() => {
            addMessage(answer, 'bot');
        }, 300);

    } catch (error) {
        console.error('[Remem] fetch error:', error);
        hideTypingIndicator();

        // Show error message
        setTimeout(() => {
            addMessage("Sorry, I'm having trouble connecting to the server. Make sure backend_cached.py is running on port 8081.", 'bot');
        }, 300);
    } finally {
        // Re-enable send button
        sendBtn.disabled = false;
        sendBtn.style.opacity = '1';
    }
}

// Add message to chat
function addMessage(content, sender) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}`;
    
    const timestamp = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    
    messageDiv.innerHTML = `
        <div class="avatar ${sender === 'user' ? 'user-avatar' : 'bot-avatar'}">
            <i class="fas ${sender === 'user' ? 'fa-user' : 'fa-robot'}"></i>
        </div>
        <div class="message-content">
            <div class="message-header">
                <span class="sender">${sender === 'user' ? 'You' : 'Nexus AI'}</span>
                <span class="time">${timestamp}</span>
            </div>
            <p>${formatMessage(content)}</p>
        </div>
    `;
    
    // Add animation with delay
    messageDiv.style.animationDelay = '0.1s';
    chatContainer.appendChild(messageDiv);
    
    // Scroll to bottom
    scrollToBottom();
    
    // Add slight bounce animation
    setTimeout(() => {
        messageDiv.style.transform = 'translateY(0)';
    }, 10);
}

// Format message (add line breaks, etc.)
function formatMessage(text) {
    return text
        .replace(/\n/g, '<br>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>');
}

// Show typing indicator
function showTypingIndicator() {
    typingIndicator.style.display = 'flex';
    scrollToBottom();
}

// Hide typing indicator
function hideTypingIndicator() {
    typingIndicator.style.display = 'none';
}

// Scroll to bottom of chat
function scrollToBottom() {
    setTimeout(() => {
        chatContainer.scrollTo({
            top: chatContainer.scrollHeight,
            behavior: 'smooth'
        });
    }, 100);
}

// Add shake animation for error
const style = document.createElement('style');
style.textContent = `
    @keyframes shake {
        0%, 100% { transform: translateX(0); }
        10%, 30%, 50%, 70%, 90% { transform: translateX(-5px); }
        20%, 40%, 60%, 80% { transform: translateX(5px); }
    }
`;
document.head.appendChild(style);