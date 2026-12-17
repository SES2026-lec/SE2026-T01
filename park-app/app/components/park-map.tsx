"use client";

import L from "leaflet";
import { useMemo } from "react";
import {
  MapContainer,
  Marker,
  Popup,
  TileLayer,
  ZoomControl,
  useMapEvents,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import {
  DANGER_TYPES,
  HACHIOJI,
  dangerTypeById,
  type DangerType,
  type Report,
} from "../lib/reports";

type ParkMapProps = {
  reports: Report[];
  onMapClick: (lat: number, lng: number) => void;
};

function createIcon(color: string, short: string) {
  return L.divIcon({
    className: "park-marker",
    html: `<div class="park-pin" style="background:${color}">${short}</div>`,
    iconSize: [36, 44],
    iconAnchor: [18, 42],
    popupAnchor: [0, -38],
  });
}

function ClickCatcher({
  onMapClick,
}: {
  onMapClick: (lat: number, lng: number) => void;
}) {
  useMapEvents({
    click(event) {
      const target = event.originalEvent.target;
      if (
        target instanceof Element &&
        target.closest(".leaflet-marker-icon, .leaflet-popup, .leaflet-control")
      ) {
        return;
      }
      onMapClick(event.latlng.lat, event.latlng.lng);
    },
  });
  return null;
}

export default function ParkMap({ reports, onMapClick }: ParkMapProps) {
  const icons = useMemo(() => {
    return Object.fromEntries(
      DANGER_TYPES.map((item) => [item.id, createIcon(item.color, item.short)]),
    ) as Record<DangerType, L.DivIcon>;
  }, []);

  return (
    <MapContainer
      center={[HACHIOJI.lat, HACHIOJI.lng]}
      zoom={15}
      zoomControl={false}
      className="h-full w-full"
      style={{ height: "100%", width: "100%" }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <ZoomControl position="bottomright" />
      <ClickCatcher onMapClick={onMapClick} />
      {reports.map((report) => {
        const kind = dangerTypeById(report.type);
        const when = new Date(report.createdAt).toLocaleString("ja-JP", {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        });
        return (
          <Marker
            key={report.id}
            position={[report.lat, report.lng]}
            icon={icons[report.type]}
          >
            <Popup>
              <div className="park-popup">
                <p className="park-popup-kind" style={{ color: kind.color }}>
                  {kind.label}
                </p>
                <h2 className="park-popup-title">{report.title}</h2>
                {report.memo ? (
                  <p className="park-popup-memo">{report.memo}</p>
                ) : (
                  <p className="park-popup-memo park-popup-empty">詳細メモはありません</p>
                )}
                <p className="park-popup-meta">
                  {when}
                  <br />
                  {report.lat.toFixed(5)}, {report.lng.toFixed(5)}
                </p>
              </div>
            </Popup>
          </Marker>
        );
      })}
    </MapContainer>
  );
}
