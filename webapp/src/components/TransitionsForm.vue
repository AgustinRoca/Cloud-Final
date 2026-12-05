<template>
<v-form v-model="valid" @submit.prevent="submit">
    <v-container style="width: 70vw">
        <v-row>
            <v-col>
                <v-text-field
                    v-model="id1"
                    :rules="amountRules"
                    label="Id of first face"
                    required
                    type="number"
                ></v-text-field>
            </v-col>
            <v-col>
                <v-text-field
                    v-model="id2"
                    :rules="amountRules"
                    label="Id of second face"
                    required
                    type="number"
                ></v-text-field>
            </v-col>
        </v-row>
        <v-row>
            <v-col>
                <v-text-field
                    v-model="amount"
                    :rules="amountRules"
                    label="Amount"
                    required
                    type="number"
                ></v-text-field>
            </v-col>
        </v-row>
        <v-row>
            <v-col>
                <v-btn
                color="primary"
                class="mr-4"
                type="submit"
                :disabled="isLoading"
                >
                Generate
                </v-btn>
                <v-progress-circular
                    indeterminate
                    color="primary"
                    v-if="isLoading"
                ></v-progress-circular>
            </v-col>
        </v-row>
    </v-container>
  </v-form>
</template>

<script>
    import axios from 'axios'
    import loading from '../mixins/loading'
    export default {
        mixins: [loading],
        data: () => ({
        valid: false,
        amount: '',
        id1: '',
        id2: '',
        amountRules: [
            v => !!v || 'Amount is required',
            v => Number.isInteger(v) > 0 || 'Amount must be an integer',
            v => Number(v) > 0 || 'Amount must be a positive integer',
        ],
        }),
        methods : {
            submit(){
                let formData = new FormData();
                formData.append('id1', this.id1)
                formData.append('id2', this.id2)
                formData.append('amount', this.amount)
                axios({
                    url: process.env.VUE_APP_API_URL + '/transition',
                    method: 'post',
                    data: formData,
                    headers: { "Content-Type": "multipart/form-data" },
                }).then((response) => {
                    console.log(response)
                    this.$emit('generated', response.data.imgs_bytes, response.data.zs)
                }).catch(this.showError)
            },
        }
    }
</script>