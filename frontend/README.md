# ARVOS AI Assistant - Professional Frontend

A modern, professional web-based frontend for the ARVOS AI Assistant, built with Next.js 14 and Tailwind CSS.

## Features

### 🎯 Core Functionality
- **Voice Assistant**: Real-time voice recognition and synthesis
- **Chat Interface**: Advanced AI chat with conversation history
- **Media Controls**: YouTube, Spotify, and local media integration
- **File Scanner**: OCR and document processing capabilities
- **Weather Widget**: Real-time weather and forecasts
- **News Widget**: Latest news from multiple sources
- **App Launcher**: Launch system and web applications
- **Memory Management**: Persistent memory system for user preferences
- **Command History**: Track and replay commands
- **Settings Panel**: Comprehensive configuration options

### 🎨 Design Features
- Modern glassmorphism UI design
- Dark theme with purple accent colors
- Responsive layout for all screen sizes
- Smooth animations and transitions
- Professional typography and spacing
- Intuitive navigation and user experience

### 🛠 Technical Stack
- **Framework**: Next.js 14 with App Router
- **Styling**: Tailwind CSS with custom design system
- **Icons**: Heroicons React
- **Animations**: Framer Motion
- **File Handling**: React Dropzone
- **Voice**: React Speech Kit
- **Notifications**: React Hot Toast

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd ARVOS_AI_Assistant_MARK_I/frontend
```

2. Install dependencies:
```bash
npm install
```

3. Set up environment variables:
```bash
cp .env.example .env.local
# Add your API keys to .env.local
```

4. Run the development server:
```bash
npm run dev
```

5. Open [http://localhost:3000](http://localhost:3000) in your browser.

## Configuration

### Environment Variables
Create a `.env.local` file in the root directory:

```env
# YouTube API Key
YOUTUBE_API_KEY=your_youtube_api_key

# Spotify Credentials
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret

# Weather API Key
OPENWEATHERMAP_API_KEY=your_weather_api_key

# News API Key
NEWS_API_KEY=your_news_api_key
```

### API Integration
The frontend is designed to work with the existing Python backend. Update the API endpoints in the component files to match your backend configuration.

## Project Structure

```
src/
├── app/                 # Next.js App Router
│   ├── layout.tsx      # Root layout
│   ├── page.tsx        # Main page
│   └── globals.css     # Global styles
├── components/         # React components
│   ├── VoiceAssistant.tsx
│   ├── ChatInterface.tsx
│   ├── MediaControls.tsx
│   ├── FileScanner.tsx
│   ├── WeatherWidget.tsx
│   ├── NewsWidget.tsx
│   ├── AppLauncher.tsx
│   ├── SettingsPanel.tsx
│   ├── MemoryPanel.tsx
│   ├── CommandHistory.tsx
│   └── StatusIndicator.tsx
└── lib/                # Utility functions
```

## Components Overview

### VoiceAssistant
- Real-time voice recognition
- Text-to-speech synthesis
- Voice style customization
- Audio level visualization

### ChatInterface
- AI chat with conversation history
- Voice and text input modes
- Message export functionality
- Typing indicators

### MediaControls
- YouTube and Spotify integration
- Local media library
- Search and playback controls
- Movie and series collection

### FileScanner
- Drag-and-drop file upload
- OCR for images
- PDF, DOCX, Excel processing
- Content export and clipboard

### WeatherWidget
- Current weather conditions
- 5-day forecast
- Multiple city support
- Weather alerts

### NewsWidget
- Latest news headlines
- Category filtering
- Article bookmarking
- News source selection

### AppLauncher
- System application launcher
- Windows Store apps
- Recent apps tracking
- Category organization

### MemoryPanel
- Persistent memory system
- Key-value storage
- Category organization
- Import/export functionality

### CommandHistory
- Command tracking and logging
- Performance statistics
- Command replay
- History export

### SettingsPanel
- Voice settings
- Appearance customization
- API configuration
- Privacy and security options

## Available Scripts

- `npm run dev` - Start development server
- `npm run build` - Build for production
- `npm run start` - Start production server
- `npm run lint` - Run ESLint

## Browser Support

- Chrome (latest)
- Firefox (latest)
- Safari (latest)
- Edge (latest)

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License.

## Support

For support and questions, please open an issue in the repository.
