import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { FluentProvider, createLightTheme, type BrandVariants } from '@fluentui/react-components'
import './index.css'
import App from './App.tsx'

const brandRamp: BrandVariants = {
  10: '#041D15',
  20: '#072E22',
  30: '#0B3D2E',
  40: '#0F4F3C',
  50: '#13654D',
  60: '#157F5E',
  70: '#1B9A73',
  80: '#2DB58A',
  90: '#56CAA3',
  100: '#82DCBE',
  110: '#AAEBD5',
  120: '#CCF3E6',
  130: '#E2F8F0',
  140: '#EEFBF6',
  150: '#F6FDF9',
  160: '#FFFFFF',
}

const lightTheme = {
  ...createLightTheme(brandRamp),
  fontFamilyBase: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  borderRadiusMedium: '10px',
  borderRadiusLarge: '14px',
  colorNeutralBackground1: '#FFFFFF',
  colorNeutralBackground2: '#F4F8F6',
  colorNeutralBackground3: '#E9F2EE',
  colorNeutralForeground1: '#0F241D',
  colorNeutralForeground2: '#3B5249',
  colorNeutralForeground3: '#5C746B',
  colorNeutralStroke1: '#DCE7E2',
  colorNeutralStroke2: '#C3D6CE',
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <FluentProvider theme={lightTheme}>
      <App />
    </FluentProvider>
  </StrictMode>,
)
