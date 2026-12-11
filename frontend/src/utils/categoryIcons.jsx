import React from 'react';
import {
  Utensils,
  ShoppingBag,
  Car,
  HeartPulse,
  GraduationCap,
  Film,
  Receipt,
  Home,
  Plane,
  Briefcase,
  Building2,
  Laptop,
  TrendingUp,
  CircleDot,
  Coffee,
  Gift,
  Shield,
} from 'lucide-react';

const ICON_MAP = {
  utensils: Utensils,
  'shopping-bag': ShoppingBag,
  car: Car,
  'heart-pulse': HeartPulse,
  'graduation-cap': GraduationCap,
  film: Film,
  receipt: Receipt,
  home: Home,
  plane: Plane,
  briefcase: Briefcase,
  'building-2': Building2,
  laptop: Laptop,
  'trending-up': TrendingUp,
  'circle-dot': CircleDot,
  coffee: Coffee,
  gift: Gift,
  shield: Shield,
};

export function CategoryIcon({ name, size = 16, color }) {
  const IconComponent = ICON_MAP[name] || CircleDot;
  return <IconComponent size={size} style={color ? { color } : undefined} aria-hidden="true" />;
}
