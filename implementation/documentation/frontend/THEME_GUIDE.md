# Theme & Color Palette Guide

## Overview

The application uses Material-UI's theming system for consistent colors throughout the app.

## Quick Start

### Using Colors in Components

**Method 1: Simple color prop**
```jsx
<Typography color="primary.main">
  This text uses the primary color
</Typography>

<Typography color="accent.main">
  This text uses the accent color
</Typography>
```

**Method 2: With sx prop (more control)**
```jsx
<Typography sx={{ color: 'primary.main', fontWeight: 'bold' }}>
  Primary color with bold text
</Typography>

<Box sx={{ bgcolor: 'accent.main', color: 'accent.contrastText', p: 2 }}>
  Accent background with contrasting text
</Box>
```

**Method 3: Using theme function (advanced)**
```jsx
<Typography
  sx={(theme) => ({
    color: theme.palette.primary.main,
    '&:hover': {
      color: theme.palette.primary.dark,
    },
  })}
>
  Hover to change color
</Typography>
```

## Available Colors

### Primary Colors
- `primary.main` - Main blue (#1976d2)
- `primary.light` - Light blue (#42a5f5)
- `primary.dark` - Dark blue (#1565c0)
- `primary.contrastText` - Text on primary background (#fff)

### Secondary Colors
- `secondary.main` - Main purple (#9c27b0)
- `secondary.light` - Light purple (#ba68c8)
- `secondary.dark` - Dark purple (#7b1fa2)
- `secondary.contrastText` - Text on secondary background (#fff)

### Accent Colors
- `accent.main` - Main orange/red (#ff5722)
- `accent.light` - Light accent (#ff8a65)
- `accent.dark` - Dark accent (#e64a19)
- `accent.contrastText` - Text on accent background (#fff)

### Semantic Colors
- `success.main` - Green for success states (#4caf50)
- `error.main` - Red for error states (#f44336)
- `warning.main` - Orange for warnings (#ff9800)
- `info.main` - Blue for info (#2196f3)

### Text Colors
- `text.primary` - Main text color (#212121)
- `text.secondary` - Muted/secondary text (#757575)

### Background Colors
- `background.default` - Page background (#fafafa)
- `background.paper` - Card/Paper background (#ffffff)

## Customizing the Theme

Edit `src/theme.js` to change colors:

```javascript
const theme = createTheme({
  palette: {
    primary: {
      main: '#YOUR_COLOR_HERE',  // Change this
      light: '#LIGHTER_VERSION',
      dark: '#DARKER_VERSION',
    },
    // ... more colors
  },
});
```

### Color Picker Tools
- [Material Design Color Tool](https://material.io/resources/color/)
- [Coolors](https://coolors.co/)
- [Adobe Color](https://color.adobe.com/)

## Common Patterns

### Heading with Primary Color
```jsx
<Typography variant="h4" color="primary.main">
  Your Heading
</Typography>
```

### Buttons with Theme Colors

**Standard Material-UI Colors:**
```jsx
<Button variant="contained" color="primary">Primary Button</Button>
<Button variant="contained" color="secondary">Secondary Button</Button>
<Button variant="contained" color="success">Success Button</Button>
<Button variant="contained" color="error">Error Button</Button>
<Button variant="contained" color="warning">Warning Button</Button>
<Button variant="contained" color="info">Info Button</Button>
```

**Custom Accent Color (now supported!):**
```jsx
<Button variant="contained" color="accent">Accent Button</Button>
<Button variant="outlined" color="accent">Accent Outlined</Button>
<Button variant="text" color="accent">Accent Text</Button>
```

**Important Note:** For buttons, use the color name **without** `.main`:
- `color="primary"` ✅
- `color="primary.main"` ❌

**Button Variants:**
```jsx
<Button variant="contained" color="primary">Contained</Button>
<Button variant="outlined" color="primary">Outlined</Button>
<Button variant="text" color="primary">Text</Button>
```

**Button Sizes:**
```jsx
<Button size="small" color="primary">Small</Button>
<Button size="medium" color="primary">Medium</Button>
<Button size="large" color="primary">Large</Button>
```

### Card with Colored Border
```jsx
<Paper sx={{ borderLeft: 3, borderColor: 'accent.main', p: 2 }}>
  Content here
</Paper>
```

### Gradient Background
```jsx
<Box
  sx={(theme) => ({
    background: `linear-gradient(45deg, ${theme.palette.primary.main}, ${theme.palette.secondary.main})`,
    color: '#fff',
    p: 3,
  })}
>
  Gradient background
</Box>
```

### Layout Title Color
```jsx
// Default (AppBar's default text color)
<Layout title="Dashboard">
  <Content />
</Layout>

// With primary color
<Layout title="Dashboard" titleColor="primary.main">
  <Content />
</Layout>

// With accent color
<Layout title="RAG System" titleColor="accent.main">
  <Content />
</Layout>

// With custom hex color
<Layout title="My Page" titleColor="#ff6b6b">
  <Content />
</Layout>
```

## Examples

Working examples are available in the `src/examples/` directory:
- `ColorExamples.jsx` - All color usage patterns
- `ButtonExamples.jsx` - Button colors and variants
- `LayoutExamples.jsx` - Layout title color examples

## Tips

1. **Use semantic colors**: Prefer `text.secondary` over hardcoded gray colors
2. **Maintain contrast**: Always check text is readable on backgrounds
3. **Be consistent**: Use the same colors for similar UI elements
4. **Test dark mode**: Consider adding dark mode theme later (see MUI docs)
5. **Use contrastText**: When using colored backgrounds, use the matching `contrastText` for readability

## Resources

- [Material-UI Theming Docs](https://mui.com/material-ui/customization/theming/)
- [Material-UI Palette Docs](https://mui.com/material-ui/customization/palette/)
- [Color System Guidelines](https://m2.material.io/design/color/the-color-system.html)
