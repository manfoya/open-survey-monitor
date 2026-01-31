"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { useRouter } from "next/navigation";
import { useTransition, useActionState, useEffect } from "react";
import { VariableDataType } from "@/features/variables/types";
import { CreateQuotaDTO } from "@/features/quotas/types";
import { createQuotaAction } from "@/features/quotas/actions/create-quota-action";
import { CreateQuotaValues } from "@/features/quotas/schemas/quota-schema";
import QuotaExpressionPreview from "./quota-expression-preview";
import useQuotaForm from "../hooks/use-quota-form";
import RuleBuilder from "./rule-builder";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Sliders } from "lucide-react";
import { Label } from "@/components/ui/label";

interface CreateQuotaFormProps {
  variables: VariableDataType[];
}

export default function CreateQuotaForm({ variables }: CreateQuotaFormProps) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();

  // Form State
  const { state: formState, actions: formActions } = useQuotaForm();
  const { description, isActive, definition } = formState;

  // Server Action
  const [state, action] = useActionState(createQuotaAction, {
    success: false,
  });

  // Effect to handle success
  useEffect(() => {
    if (state.success) {
      toast.success(state.message || "Quota créé avec succès");
      router.push("/quotas");
      router.refresh();
    } else if (state.message && !state.success) {
      toast.error(state.message);
    }
  }, [state.success, state.message, router]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();

    // Client-side quick checks
    if (definition.rules.length === 0) {
      toast.error("Définition incomplète", {
        description: "Veuillez ajouter au moins une condition pour ce quota.",
      });
      return;
    }

    startTransition(() => {
      const payload: CreateQuotaDTO = {
        description,
        is_active: isActive,
        definition,
      };
      action(payload);
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-8">
      <div className="grid gap-6">
        {/* Informations Générales */}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Informations générales</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="description">Description / Nom du quota</Label>
              <Input
                id="description"
                value={description}
                onChange={(e) =>
                  formActions.onDescriptionChange(e.target.value)
                }
                placeholder="Ex: Femmes 18-25 ans à Dakar"
                required
                disabled={isPending}
                aria-invalid={!!state.errors?.description}
              />
              {state.errors?.description && (
                <p className="text-xs text-red-500">
                  {state.errors.description}
                </p>
              )}
              <p className="text-sm text-muted-foreground">
                Donnez un nom clair qui décrit la population ciblée.
              </p>
            </div>

            <div className="flex flex-row items-center justify-between rounded-lg border p-4">
              <div className="space-y-0.5">
                <Label htmlFor="is_active" className="text-base">
                  Activer ce quota
                </Label>
                <p className="text-sm text-muted-foreground">
                  Rend ce quota disponible pour les enquêtes.
                </p>
              </div>
              <Switch
                id="is_active"
                checked={isActive}
                onCheckedChange={formActions.onIsActiveChange}
                disabled={isPending}
              />
            </div>
          </CardContent>
        </Card>

        {/* Constructeur de Règles */}
        <Card className={state.errors?.definition ? "border-red-500" : ""}>
          <CardHeader>
            <CardTitle className="text-lg flex items-center gap-2">
              <Sliders className="h-5 w-5" />
              Définition des règles
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <RuleBuilder
              variables={variables}
              value={definition}
              onChange={formActions.onDefinitionChange}
            />

            <QuotaExpressionPreview
              definition={definition}
              variables={variables}
            />
            {state.errors?.definition && (
              <p className="text-xs text-red-500">{state.errors.definition}</p>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="flex justify-end gap-4">
        <Button
          type="button"
          variant="outline"
          onClick={() => router.back()}
          disabled={isPending}
        >
          Annuler
        </Button>
        <Button type="submit" disabled={isPending}>
          {isPending ? "Enregistrement..." : "Créer le quota"}
        </Button>
      </div>
    </form>
  );
}
