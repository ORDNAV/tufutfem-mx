# ─── Stage 1: Dependencies ─────────────────────────────────────
FROM node:20-alpine AS deps

WORKDIR /app
COPY package.json ./

# Install only production dependencies
RUN npm install --omit=dev --no-fund --no-audit

# ─── Stage 2: Production image ──────────────────────────────────
FROM node:20-alpine AS runner

# Security: create non-root user
RUN addgroup -S tff && adduser -S tff -G tff

WORKDIR /app

# Copy deps from stage 1
COPY --from=deps /app/node_modules ./node_modules

# Copy source files
COPY --chown=tff:tff . .

# Remove dev files not needed in container
RUN rm -f .env.example README.md *.test.js

# Set permissions
RUN chown -R tff:tff /app

# Switch to non-root user
USER tff

# Expose port
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -qO- http://localhost:3000/health || exit 1

# Use node directly (no npm = smaller attack surface)
CMD ["node", "server.js"]
