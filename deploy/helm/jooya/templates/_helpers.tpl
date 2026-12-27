{{/*
Expand the name of the chart.
*/}}
{{- define "jooya.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
*/}}
{{- define "jooya.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Common labels matching Resana standards.
*/}}
{{- define "jooya.labels" -}}
helm.sh/chart: {{ include "jooya.name" . }}-{{ .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ include "jooya.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
resana.ai/product: jooya
{{- end }}

{{/*
Selector labels.
*/}}
{{- define "jooya.selectorLabels" -}}
app.kubernetes.io/name: {{ include "jooya.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/* Image pins use the actual image name, including shared API images. */}}
{{- define "jooya.workloadImage" -}}
{{- $cfg := .root.Values.image -}}
{{- $repo := default (printf "%s/%s/%s" $cfg.registry $cfg.repository .leaf) .repository -}}
{{- $digest := get ($cfg.digests | default dict) .leaf -}}
{{- if $digest -}}
{{- if not (regexMatch "^sha256:[0-9a-f]{64}$" $digest) -}}
{{- fail (printf "image.digests.%s must be a lowercase sha256 digest" .leaf) -}}
{{- end -}}
{{- printf "%s@%s" $repo $digest -}}
{{- else if $cfg.requireDigests -}}
{{- fail (printf "image.digests.%s is required when image.requireDigests is true" .leaf) -}}
{{- else -}}
{{- printf "%s:%s" $repo (.tag | default $cfg.tag | default .root.Chart.AppVersion) -}}
{{- end -}}
{{- end -}}
